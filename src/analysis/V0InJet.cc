#include "V0InJet.h"
#include "TMath.h"

// Register the module with the base class
RegisterAnalysisModule<V0InJet> V0InJet::reg("V0InJet");

V0InJet::V0InJet(std::string name_in) : name(name_in)
{
  std::cout << "-@-Creating " << name << std::endl;
}

V0InJet::~V0InJet()
{
  std::cout << "-$-Deleting " << name << std::endl;
}

int V0InJet::ReadOptionParametersFromXML()
{
  for (auto var : variables)
  {
    if (var != "pt" && var != "r")
    {
      std::cerr << "[V0InJet] ERROR: unknown variable: " << var << ". Exit." << std::endl;
      exit(-1);
    }
  }
  return pids.size();
}

// Called for all particles, before the selection of the jet constituents
void V0InJet::FeedParticle(std::shared_ptr<Particle> p)
{
  for (int ip = 0; ip < pids.size(); ip++)
  {
    if (p->pid() == pids[ip])
    {
      v0_list.push_back(p);
      v0_species.push_back(ip);
      return;
    }
  }
}

void V0InJet::ClearFedParticles()
{
  v0_list.clear();
  v0_species.clear();
}

void V0InJet::SetObservable(int i_tag_particle, fastjet::PseudoJet jet,
                            std::vector<std::shared_ptr<Particle>> particle_list,
                            int ir, int ijp, int ijr)
{
  for (int iv = 0; iv < variables.size(); iv++)
  {
    for (int ipp = 0; ipp < particlePtMin.size(); ipp++)
    {
      for (int ipr = 0; ipr < particleRapMin.size(); ipr++)
      {
        std::vector<int> index;
        for (int ip = 0; ip < pids.size(); ip++)
        {
          index.push_back(GetHistIndex(iv, ir, ijp, ijr, ipp, ipr, ip));
          hist_list[index[ip]]->JetTriggered();
        }

        for (int i = 0; i < v0_list.size(); i++)
        {
          auto p = v0_list[i];
          double pt = p->perp();
          double rapidity = fabs(particle_rap_ptr->Val(p));

          if (pt < particlePtMin[ipp] || pt >= particlePtMax[ipp] ||
              rapidity < particleRapMin[ipr] || rapidity >= particleRapMax[ipr])
          {
            continue;
          }

          double delta_eta = p->eta() - jet.eta();
          double delta_phi = jet.delta_phi_to(p->GetPseudoJet());
          double delta_r = TMath::Sqrt(delta_eta * delta_eta + delta_phi * delta_phi);
          double n = sub_ptr->nSub(p);

          if (variables[iv] == "r")
          {
            hist_list[index[v0_species[i]]]->Fill(delta_r, n);
          }
          else if (delta_r < jetR[ir])
          {
            hist_list[index[v0_species[i]]]->Fill(pt, n);
          }
        }
      } // ipr
    }   // ipp
  }     // iv
}

void V0InJet::CombineHist(int iv, int ir, int ijp, int ijr, int ipp, int ipr, int ip)
{
  std::string hist_name = GetHistName(iv, ir, ijp, ijr, ipp, ipr, ip);
  std::cout << "[V0InJet] hist_name = " << hist_name << std::endl;

  auto total_hist = CreateHist(hist_name, iv);
  total_hist->Init();

  double nJetTotal = 0.0;

  for (auto hist : hist_list)
  {
    double n_ev = hist->Nev();
    if (n_ev != 0)
    {
      nJetTotal += hist->GetNjetSigmaOverEev();
      total_hist->Add(hist, hist->Sigma() / n_ev);
    }
  }

  // cross section weighted number of V0s (value) and of jets (n_jet)
  total_hist->JetTriggered(nJetTotal);
  total_hist->Print("count_");

  if (nJetTotal != 0)
  {
    double factor = 1.0 / nJetTotal;
    if (variables[iv] == "pt")
    {
      factor /= TMath::Pi() * jetR[ir] * jetR[ir];
    }
    total_hist->Scale(factor, "width");
    total_hist->Print("v0injet_");
  }
  else
  {
    std::cout << "[V0InJet] 0-total Jet" << std::endl;
    std::cout << "[V0InJet] Skip. " << std::endl;
  }

  total_hist->DeleteTH();
}
