#!/usr/bin/env python3
import argparse
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor


WSU_LINK_BASE = "/wsu/home/go/go54/go5410/ritoban_data_links"
# WSU_LINK_BASE = "./test/"

# Cross sections used only for ptHat bins in which no run has a valid sigmaGen
DEFAULT_SIGMA_TABLE = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "sigma_table_PbPb5020_EPS09LO.txt"
)
SIGMA_LINE = re.compile(r"^#\s+sigmaGen\s+(\S+)\s+sigmaErr\s+(\S+)\s*$")


def read_tag_text(root, tag):
    el = root.find(".//" + tag)
    if el is None or el.text is None:
        return None
    return el.text.strip()


def parse_int(s):
    if s is None:
        return None
    m = re.search(r"-?\d+", s)
    return int(m.group(0)) if m else None


def write_ptHat_summary(run_counter, outfile):
    """
    Format:

      <ptHat>
        <Item>pmin(first)</Item>
        <Item>pmax(bin1)</Item>
        <RunNum>nrun(bin1)</RunNum>
        <Item>pmax(bin2)</Item>
        <RunNum>nrun(bin2)</RunNum>
        ...
      </ptHat>
    """
    with open(outfile, "w") as f:
        f.write("<ptHat>\n")

        items = sorted(run_counter.items())  # [((pmin, pmax), nrun), ...]
        for i, ((pmin, pmax), nrun) in enumerate(items):
            if i == 0:
                f.write(f"  <Item>{pmin}</Item>\n")
            f.write(f"  <Item>{pmax}</Item>\n")
            f.write(f"  <RunNum>{nrun}</RunNum>\n")

        f.write("</ptHat>\n")


def ensure_dir(path, dry_run=False):
    if os.path.isdir(path):
        return
    if dry_run:
        print(f"DRY-RUN: would create directory: {path}")
        return
    os.makedirs(path, exist_ok=True)


def write_mapping_tsv(rows, outfile, dry_run=False):
    """
    rows: list of dict with keys:
      symlink_path, target_dat, xml_name, pmin, pmax, run_idx, created(bool), reason(str)
    """
    if dry_run:
        print(f"DRY-RUN: would write mapping table to: {outfile}")
        return

    with open(outfile, "w") as f:
        f.write("\t".join([
            "symlink_path",
            "target_dat",
            "xml_name",
            "pTHatMin",
            "pTHatMax",
            "run_idx",
            "created",
            "reason"
        ]) + "\n")
        for r in rows:
            f.write("\t".join([
                str(r.get("symlink_path", "")),
                str(r.get("target_dat", "")),
                str(r.get("xml_name", "")),
                str(r.get("pmin", "")),
                str(r.get("pmax", "")),
                str(r.get("run_idx", "")),
                str(r.get("created", "")),
                str(r.get("reason", "")),
            ]) + "\n")


# ------------------------------------------------------------
# cross section (sigmaGen) files
# ------------------------------------------------------------
def read_sigma_last_line(path):
    """(sigma, err) from the last line of a .dat file, or None if the file is truncated."""
    with open(path, "rb") as f:
        f.seek(max(0, os.path.getsize(path) - 1000))
        lines = f.read().decode("ascii", "replace").rstrip().split("\n")
    m = SIGMA_LINE.match(lines[-1])
    if not m:
        return None
    try:
        sigma, err = float(m.group(1)), float(m.group(2))
    except ValueError:
        return None
    if not (math.isfinite(sigma) and math.isfinite(err) and sigma > 0):
        return None
    return sigma, err


def read_sigma_table(path):
    """Returns ({(pmin, pmax): (sigma, err)}, {setting: value})."""
    table, settings = {}, {}
    with open(path) as f:
        for line in f:
            w = line.split()
            if not w:
                continue
            if w[0] == "#@":
                settings[w[1]] = float(w[2])
            elif not w[0].startswith("#"):
                table[(int(w[0]), int(w[1]))] = (float(w[2]), float(w[3]))
    return table, settings


def check_table_settings(xml_path, settings):
    """List of differences between a run's XML and the settings of the sigma table."""
    root = ET.parse(xml_path).getroot()
    text = "\n".join(root.itertext())
    use = re.findall(r"PDF:useHardNPDF[AB]\s*=\s*(\w+)", text)
    sets = [float(x) for x in re.findall(r"PDF:nPDFSet[AB]\s*=\s*(\d+)", text)]
    diffs = []
    if root.find(".//ImpParMean") is not None or any(
            isinstance(el.tag, str) and el.tag.startswith("CustomModule") for el in root.iter()):
        diffs.append("impact-parameter-dependent nPDF")
    if len(use) != 2 or any(u.lower() not in ("on", "true", "1", "yes") for u in use):
        diffs.append("nPDF is not switched on for both beams")
    if len(sets) != 2 or any(x != settings["nPDFSet"] for x in sets):
        diffs.append(f"nPDFSet {sets} (table: {settings['nPDFSet']:g})")
    ecm = read_tag_text(root, "eCM")
    if ecm is None or float(ecm) != settings["eCM"]:
        diffs.append(f"eCM {ecm} (table: {settings['eCM']:g})")
    return diffs


def collect_sigma(runs, table_path):
    """
    runs: {(pmin, pmax): [(run_idx, dat_path, xml_path), ...]}
    For each bin: mean of sigmaGen over the complete runs; the table only if there is none.
    Exits if a bin gets no cross section.
    """
    jobs = [(key, idx, dat) for key, items in runs.items() for idx, dat, _ in items]
    with ThreadPoolExecutor(8) as ex:
        values = list(ex.map(lambda j: read_sigma_last_line(j[2]), jobs))
    found, truncated = defaultdict(list), defaultdict(list)
    for (key, idx, _), v in zip(jobs, values):
        if v is None:
            truncated[key].append(idx)
        else:
            found[key].append(v)

    table, settings = read_sigma_table(table_path) if table_path else ({}, {})
    rows, errors = [], []
    for key in sorted(runs):
        v = found[key]
        if v:
            sigma = sum(x[0] for x in v) / len(v)
            err = math.sqrt(sum(x[1] ** 2 for x in v)) / len(v)
            source = "runs"
        elif key in table:
            diffs = check_table_settings(runs[key][0][2], settings)
            if diffs:
                errors.append(f"[pTHat {key[0]},{key[1]}] table does not match the runs: " + "; ".join(diffs))
                continue
            sigma, err = table[key]
            source = os.path.basename(table_path)
        else:
            errors.append(f"[pTHat {key[0]},{key[1]}] no complete run and not in the table")
            continue
        rows.append({
            "key": key, "sigma": sigma, "err": err, "source": source,
            "n_valid": len(v), "n_runs": len(runs[key]), "truncated": sorted(truncated[key]),
        })
    if errors:
        print("\nERROR: no usable cross section for some bins. Nothing was written.", file=sys.stderr)
        for e in errors:
            print("  " + e, file=sys.stderr)
        sys.exit(1)

    n_trunc = sum(len(r["truncated"]) for r in rows)
    print(f"\n=== Cross sections: {len(rows)} bins, {n_trunc} truncated run(s) ===")
    for r in rows:
        if r["truncated"]:
            print(f"{r['key'][0]:>6} {r['key'][1]:>6}  ->  sigma = {r['sigma']:.6g} from "
                  f"{r['source']} ({r['n_valid']}/{r['n_runs']} runs complete)")
    return rows


def write_sigma_files(rows, link_dir, dry_run=False):
    """SigmaHardBin{pmin}_{pmax}.out for each bin (read by JetAnalysis) and sigma_summary.tsv."""
    if dry_run:
        print(f"DRY-RUN: would write {len(rows)} SigmaHardBin*.out and sigma_summary.tsv to: {link_dir}")
        return
    for r in rows:
        with open(os.path.join(link_dir, "SigmaHardBin{}_{}.out".format(*r["key"])), "w") as f:
            f.write(f"{r['sigma']!r} {r['err']!r}\n")
    with open(os.path.join(link_dir, "sigma_summary.tsv"), "w") as f:
        f.write("pTHatMin\tpTHatMax\tsigma\tsigmaErr\tsource\tcomplete_runs\truns\ttruncated_run_idx\n")
        for r in rows:
            f.write("\t".join(str(x) for x in [
                r["key"][0], r["key"][1], repr(r["sigma"]), repr(r["err"]), r["source"],
                r["n_valid"], r["n_runs"], ",".join(map(str, r["truncated"])) or "-",
            ]) + "\n")
    print(f"{len(rows)} SigmaHardBin*.out and sigma_summary.tsv written to: {link_dir}")


def runs_from_links(link_dir, folder):
    """Runs of an existing link directory, in the form collect_sigma() needs."""
    runs = defaultdict(list)
    for name in os.listdir(link_dir):
        m = re.match(r"^JetscapeHadronListBin(\d+)_(\d+)_Run(\d+)\.out$", name)
        if not m:
            continue
        dat = os.path.realpath(os.path.join(link_dir, name))
        num = re.match(r"^jet_(\d+)_final_state_hadrons\.dat$", os.path.basename(dat))
        if not num or not os.path.exists(dat) or os.path.dirname(dat) != os.path.realpath(folder):
            print(f"ERROR: unexpected link target: {name} -> {dat}", file=sys.stderr)
            sys.exit(1)
        xml = os.path.join(folder, f"jet_Run{num.group(1)}.xml")
        runs[(int(m.group(1)), int(m.group(2)))].append((int(m.group(3)), dat, xml))
    if not runs:
        print(f"ERROR: no links in {link_dir}", file=sys.stderr)
        sys.exit(1)
    return runs


def main():
    ap = argparse.ArgumentParser(
        description=(
            "Scan jet_RunX.xml, read pTHatMin/Max, create symlinks "
            "JetscapeHadronListBin{pmin}_{pmax}_Run{run_idx}.out -> jet_X_final_state_hadrons.dat, "
            "and write the cross section of each ptHat bin (SigmaHardBin*.out, sigma_summary.tsv), "
            "ptHat summary XML and mapping table. See README.md in this directory.\n\n"
            "IMPORTANT: This script pre-checks that ALL target .dat files exist before creating any symlink. "
            "If any are missing, it prints the full missing list and exits with error without creating links "
            "(use --skip-missing to leave those runs out)."
        )
    )
    ap.add_argument(
        "folder",
        help="Folder containing jet_Run*.xml (and usually the .dat files)"
    )
    ap.add_argument(
        "--dry-run",
        action="store_true",
        help="Do not create links; just print what would happen"
    )
    ap.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing symlinks/files at link path"
    )
    ap.add_argument(
        "--pattern",
        default=r"^jet_Run(\d+)\.xml$",
        help="Regex for XML filenames (default: ^jet_Run(\\d+)\\.xml$)"
    )
    ap.add_argument(
        "--link-pattern",
        default="JetscapeHadronListBin{pmin}_{pmax}_Run{run_idx}.out",
        help="Pattern for symlink names (default: JetscapeHadronListBin{pmin}_{pmax}_Run{run_idx}.out)"
    )
    ap.add_argument(
        "--link-dir",
        default=None,
        help=(
            "Directory where symlinks will be created. "
            "If omitted, defaults to "
            "/wsu/home/go/go54/go5410/ritoban_data_links/<basename(folder)>"
        )
    )
    ap.add_argument(
        "--summary-filename",
        default="ptHat_summary.xml",
        help="Filename for ptHat summary XML (default: ptHat_summary.xml)"
    )
    ap.add_argument(
        "--summary-in-input-folder",
        action="store_true",
        help="Write ptHat summary into the input folder instead of link-dir"
    )
    ap.add_argument(
        "--mapping-filename",
        default="link_mapping.tsv",
        help="Filename for mapping table TSV (default: link_mapping.tsv)"
    )
    ap.add_argument(
        "--mapping-in-input-folder",
        action="store_true",
        help="Write mapping table into the input folder instead of link-dir"
    )
    ap.add_argument(
        "--missing-list-filename",
        default="missing_targets.tsv",
        help="Filename for missing-target list (TSV) written when missing targets are found (default: missing_targets.tsv)"
    )
    ap.add_argument(
        "--missing-in-input-folder",
        action="store_true",
        help="Write missing-target list into the input folder instead of link-dir when missing targets are found"
    )
    ap.add_argument(
        "--skip-missing",
        action="store_true",
        help=(
            "Skip runs whose .dat file does not exist (e.g. jobs that never produced output) "
            "instead of stopping. Skipped runs get no run index and are not counted in the ptHat summary; "
            "they are listed in the missing-target TSV"
        )
    )
    ap.add_argument(
        "--sigma-table",
        default=DEFAULT_SIGMA_TABLE,
        help=(
            "Table of cross sections for ptHat bins without any complete run. It is used only if "
            "eCM and nPDF of the runs match the table (default: sigma_table_PbPb5020_EPS09LO.txt "
            "next to this script)"
        )
    )
    ap.add_argument(
        "--sigma-only",
        action="store_true",
        help="Only (re)write the SigmaHardBin files for the links that already exist; links are not touched"
    )

    args = ap.parse_args()

    folder = os.path.abspath(args.folder)
    if not os.path.isdir(folder):
        print(f"ERROR: not a directory: {folder}", file=sys.stderr)
        sys.exit(1)

    # decide link output directory (NO prefix logic)
    if args.link_dir is not None:
        link_dir = os.path.abspath(args.link_dir)
    else:
        link_dir = os.path.join(WSU_LINK_BASE, os.path.basename(folder))

    if args.sigma_only:
        print(f"Input folder : {folder}")
        print(f"Link folder  : {link_dir}")
        if not os.path.isdir(link_dir):
            print(f"ERROR: not a directory: {link_dir}", file=sys.stderr)
            sys.exit(1)
        rows = collect_sigma(runs_from_links(link_dir, folder), args.sigma_table)
        write_sigma_files(rows, link_dir, dry_run=args.dry_run)
        return

    ensure_dir(link_dir, dry_run=args.dry_run)

    print(f"Input folder : {folder}")
    print(f"Link output  : {link_dir}")

    rx = re.compile(args.pattern)

    run_counter = defaultdict(int)   # (pmin,pmax) -> next run index
    # planned[(pmin,pmax)] = list of dicts including run_idx etc.
    planned = defaultdict(list)

    xml_files = sorted(name for name in os.listdir(folder) if rx.match(name))

    if not xml_files:
        print("No matching XML files found.", file=sys.stderr)
        sys.exit(1)
    else:
        print(f"Found {len(xml_files)} XML files to process.")

    # mapping rows (write at end)
    mapping_rows = []

    skipped = []  # runs without .dat (only with --skip-missing)

    # --------------------------------------------------------
    # scan XML files
    # --------------------------------------------------------
    for xml_name in xml_files:
        print(f"Processing {xml_name}...")
        xml_path = os.path.join(folder, xml_name)

        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
        except Exception as e:
            print(f"WARNING: failed to parse {xml_name}: {e}", file=sys.stderr)
            continue

        pmin = parse_int(read_tag_text(root, "pTHatMin"))
        pmax = parse_int(read_tag_text(root, "pTHatMax"))
        outfn = read_tag_text(root, "outputFilename")

        if pmin is None or pmax is None:
            print(f"WARNING: {xml_name}: missing pTHatMin/pTHatMax; skipped", file=sys.stderr)
            continue
        if outfn is None:
            print(f"WARNING: {xml_name}: missing outputFilename; skipped", file=sys.stderr)
            continue

        base = os.path.basename(outfn.rstrip("/"))
        target_dat = os.path.join(folder, f"{base}_final_state_hadrons.dat")

        key = (pmin, pmax)

        # skip BEFORE numbering, so that run indices stay contiguous
        if args.skip_missing and not os.path.exists(target_dat):
            print(f"WARNING: no .dat file, skip run: {xml_name} [pTHat {pmin},{pmax}]", file=sys.stderr)
            skipped.append((pmin, pmax, xml_name, target_dat))
            continue

        run_idx = run_counter[key]
        run_counter[key] += 1

        link_name = args.link_pattern.format(pmin=pmin, pmax=pmax, run_idx=run_idx)
        link_path = os.path.join(link_dir, link_name)

        planned[key].append({
            "xml_name": xml_name,
            "target_dat": target_dat,
            "link_name": link_name,
            "link_path": link_path,
            "pmin": pmin,
            "pmax": pmax,
            "run_idx": run_idx,
        })

    # --------------------------------------------------------
    # pre-check: ensure ALL target .dat files exist BEFORE creating any symlink
    # --------------------------------------------------------
    missing = []  # list of dicts: {xml_name, target_dat, pmin, pmax, run_idx}
    required_total = 0

    for (pmin, pmax), items in planned.items():
        for item in items:
            required_total += 1
            target_dat = item["target_dat"]
            if not os.path.exists(target_dat):
                missing.append({
                    "xml_name": item["xml_name"],
                    "target_dat": target_dat,
                    "pmin": item["pmin"],
                    "pmax": item["pmax"],
                    "run_idx": item["run_idx"],
                })

    if missing:
        missing_sorted = sorted(missing, key=lambda d: (d["pmin"], d["pmax"], d["run_idx"], d["xml_name"]))

        print("\nERROR: Some final_state_hadrons.dat files are missing.", file=sys.stderr)
        print("       No symlinks were created.", file=sys.stderr)
        print(f"Missing count: {len(missing_sorted)} / total required: {required_total}", file=sys.stderr)
        print("----- Missing file list (detailed) -----", file=sys.stderr)

        for m in missing_sorted:
            print(
                f"[pTHat {m['pmin']},{m['pmax']}] run_idx={m['run_idx']}  "
                f"xml={m['xml_name']}  missing={m['target_dat']}",
                file=sys.stderr
            )

        uniq_paths = sorted({m["target_dat"] for m in missing_sorted})
        print("\n----- Unique missing paths -----", file=sys.stderr)
        for p in uniq_paths:
            print(p, file=sys.stderr)

        # Also write a TSV file listing missing targets (useful for later fixing)
        missing_dir = folder if args.missing_in_input_folder else link_dir
        ensure_dir(missing_dir, dry_run=args.dry_run)
        missing_path = os.path.join(missing_dir, args.missing_list_filename)

        if args.dry_run:
            print(f"\nDRY-RUN: would write missing-target list to: {missing_path}", file=sys.stderr)
        else:
            with open(missing_path, "w") as f:
                f.write("\t".join(["pTHatMin", "pTHatMax", "run_idx", "xml_name", "missing_target_dat"]) + "\n")
                for m in missing_sorted:
                    f.write("\t".join([
                        str(m["pmin"]),
                        str(m["pmax"]),
                        str(m["run_idx"]),
                        str(m["xml_name"]),
                        str(m["target_dat"]),
                    ]) + "\n")
            print(f"\nMissing-target list written to: {missing_path}", file=sys.stderr)

        sys.exit(1)

    # --------------------------------------------------------
    # cross sections (stops here, before any link is made, if a bin has none)
    # --------------------------------------------------------
    sigma_rows = collect_sigma(
        {key: [(i["run_idx"], i["target_dat"], os.path.join(folder, i["xml_name"])) for i in items]
         for key, items in planned.items()},
        args.sigma_table,
    )

    # --------------------------------------------------------
    # create symlinks
    # --------------------------------------------------------
    created = 0
    for (pmin, pmax), items in planned.items():
        for item in items:
            xml_name = item["xml_name"]
            target_dat = item["target_dat"]
            link_name = item["link_name"]
            link_path = item["link_path"]
            run_idx = item["run_idx"]

            row = {
                "symlink_path": link_path,
                "target_dat": target_dat,
                "xml_name": xml_name,
                "pmin": pmin,
                "pmax": pmax,
                "run_idx": run_idx,
                "created": False,
                "reason": "",
            }

            # At this point, target_dat is guaranteed to exist (pre-check),
            # but keep the guard anyway (defensive).
            if not os.path.exists(target_dat):
                msg = (
                    f"WARNING: target not found, skip link: {link_name} -> "
                    f"{os.path.basename(target_dat)} (from {xml_name})"
                )
                print(msg, file=sys.stderr)
                row["reason"] = "target_missing"
                mapping_rows.append(row)
                continue

            if os.path.lexists(link_path):
                if args.force:
                    if not args.dry_run:
                        os.remove(link_path)
                else:
                    print(f"WARNING: link exists, skip (use --force): {link_name}", file=sys.stderr)
                    row["reason"] = "link_exists"
                    mapping_rows.append(row)
                    continue

            rel_target = os.path.relpath(target_dat, start=os.path.dirname(link_path))

            if args.dry_run:
                print(f"DRY-RUN: ln -s {rel_target} {link_path}   (from {xml_name})")
                row["reason"] = "dry_run"
                mapping_rows.append(row)
            else:
                try:
                    print(f"Creating symlink: {link_name} -> {os.path.basename(target_dat)} (from {xml_name})")
                    os.symlink(rel_target, link_path)
                    created += 1
                    row["created"] = True
                    row["reason"] = "created"
                    mapping_rows.append(row)
                    print("  Created")
                except PermissionError:
                    # record and re-raise: permissions are critical; but mapping table should still be useful
                    row["reason"] = "permission_denied"
                    mapping_rows.append(row)
                    raise

    # --------------------------------------------------------
    # console summary
    # --------------------------------------------------------
    print("\n=== Summary (pTHatMin, pTHatMax) -> #Runs ===")
    for (pmin, pmax), nrun in sorted(run_counter.items()):
        print(f"{pmin:>6} {pmax:>6}  ->  {nrun}")

    # --------------------------------------------------------
    # write ptHat summary XML
    # --------------------------------------------------------
    summary_dir = folder if args.summary_in_input_folder else link_dir
    ensure_dir(summary_dir, dry_run=args.dry_run)
    summary_path = os.path.join(summary_dir, args.summary_filename)

    if args.dry_run:
        print(f"\nDRY-RUN: would write ptHat summary to: {summary_path}")
    else:
        write_ptHat_summary(run_counter, summary_path)
        print(f"\nptHat summary written to: {summary_path}")

    write_sigma_files(sigma_rows, link_dir, dry_run=args.dry_run)

    # --------------------------------------------------------
    # list of skipped runs (--skip-missing)
    # --------------------------------------------------------
    if skipped:
        print(f"\nSkipped {len(skipped)} run(s) without .dat file.")
        missing_dir = folder if args.missing_in_input_folder else link_dir
        missing_path = os.path.join(missing_dir, args.missing_list_filename)
        if args.dry_run:
            print(f"DRY-RUN: would write skipped-run list to: {missing_path}")
        else:
            with open(missing_path, "w") as f:
                f.write("\t".join(["pTHatMin", "pTHatMax", "run_idx", "xml_name", "missing_target_dat"]) + "\n")
                for pmin, pmax, xml_name, target_dat in sorted(skipped):
                    f.write(f"{pmin}\t{pmax}\tskipped\t{xml_name}\t{target_dat}\n")
            print(f"Skipped-run list written to: {missing_path}")

    # --------------------------------------------------------
    # write mapping table
    # --------------------------------------------------------
    mapping_dir = folder if args.mapping_in_input_folder else link_dir
    ensure_dir(mapping_dir, dry_run=args.dry_run)
    mapping_path = os.path.join(mapping_dir, args.mapping_filename)
    write_mapping_tsv(mapping_rows, mapping_path, dry_run=args.dry_run)

    if not args.dry_run:
        print(f"Mapping table written to: {mapping_path}")
    else:
        print(f"DRY-RUN: would write mapping table to: {mapping_path}")

    if args.dry_run:
        print("\n(DRY-RUN) No links created.")
    else:
        print(f"\nCreated {created} symlink(s).")


if __name__ == "__main__":
    main()