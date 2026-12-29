# format_ritoban_style_filenames.py

Ritoban の JETSCAPE データ(`jet_<N>_final_state_hadrons.dat` と `jet_Run<N>.xml`)を JetAnalysis で読める形にするスクリプト。
元のフォルダには書き込まず、`~/ritoban_data_links/<フォルダ名>/` に次のものを作る。

| ファイル | 内容 |
|---|---|
| `JetscapeHadronListBin<lo>_<hi>_Run<i>.out` | 元の `.dat` へのリンク |
| `SigmaHardBin<lo>_<hi>.out` | ptHat ビンの断面積 `sigma sigmaErr`(JetAnalysis が読む) |
| `sigma_summary.tsv` | 各ビンの sigma、その出どころ、正常な Run の数、途中切れの Run |
| `ptHat_summary.xml` | 解析用 XML に貼る `<ptHat>` |
| `link_mapping.tsv` | リンクと元ファイルの対応 |
| `missing_targets.tsv` | `.dat` のない Run(あるときだけ) |

## 使い方

```
R=/rs/rs_grp_majshen/tier1/ritoban
# 3d (alphaS = 0.425)
python3 format_ritoban_style_filenames.py $R/PbPb2030a_170_alphaS_0p425_n7_sd_3d
python3 format_ritoban_style_filenames.py $R/PbPb4050a_170_alphaS_0p425_n7_sd_3d --skip-missing
# pp (3d の基準)
python3 format_ritoban_style_filenames.py $R/ppNNPDFpthatbin
# alphaS = 0.45: リンクはそのままで sigma ファイルだけ作る
python3 format_ritoban_style_filenames.py $R/rmatter2030NuclEffAlphaS0p45Tc135 --sigma-only
```

| オプション | 動作 |
|---|---|
| `--dry-run` | 何も書かずに、行う内容だけ表示する |
| `--skip-missing` | `.dat` のない Run を飛ばす(付けないと、1 つでもあれば止まる) |
| `--sigma-only` | 今あるリンクから sigma ファイルだけ作り直す |
| `--force` | 今あるリンクを上書きする |
| `--sigma-table FILE` | 補完用の sigma の表(既定: `sigma_table_PbPb5020_EPS09LO.txt`) |

ほかのオプションは `--help` を参照。

## sigma の決め方

1. 同じビンの正常に終わった Run の `sigmaGen`(ファイルの最後の行)の平均。
2. 正常な Run が 1 つもないビンだけ、`sigma_table_PbPb5020_EPS09LO.txt` の値。
3. どちらもなければ、何も書かずにエラーで止まる。

表は Ritoban から届いたもので、Pb+Pb 5.02 TeV、nPDF は EPS09 LO(impact parameter 依存なし)。pp には使えない。
Run の XML の `eCM` か `nPDFSet` が表と違うとき、または impact parameter 依存の nPDF(`ImpParMean` か `CustomModule...`)のときは、表を使わずに止まる。
表を使っているのは 3d の 4 ビンだけ(10-20%: 80-90, 90-100 / 20-30%: 90-100, 100-110)。

## 途中切れの Run

最後に `sigmaGen` の行がないファイル。sigma の平均には入れないが、イベントは使う(最後の 1 イベントだけ除く)。

## 解析用 XML

`config/` の `*_ritoban_<cent>.xml` が alphaS = 0.45、`*_ritoban_3d_<cent>.xml` が 3d、`*_ritoban_3d_pp.xml` が 3d の基準の pp(`ppNNPDFpthatbin`)。どれも次の設定で sigma ファイルを読む。

| `<sigmaLastLine>` | 意味 |
|---|---|
| `0` | イベントのファイルに `sigmaGen` の行がない。sigma は `<sigma>` の別ファイルから |
| `1` | sigma を各ファイルの最後の `sigmaGen` の行から読む |
| `2` | `sigmaGen` の行はあるが、sigma は `<sigma>` の別ファイルから(**ritoban はこれ**) |

`sigmaGen` の行があるファイルに `0` を使うと、Run ごとに空のイベントを 1 つ余分に数える。

## Run が増えたとき

1. `--force` を付けて流し直す(リンク、sigma、`ptHat_summary.xml` が更新される)。Run 番号が振り直されるので、そのフォルダを読むジョブが動いていないときに行う。
2. 新しい `ptHat_summary.xml` の中身を、解析用 XML の `<ptHat>` に貼る。
