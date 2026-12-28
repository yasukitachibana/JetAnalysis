#ifndef V0INJET_H
#define V0INJET_H

#include "AnalysisModuleStandard.h"
#include <iostream>

// K0S, Lambda and AntiLambda (undecayed, "V0") associated with charged jets.
//
// Jets are made of charged particles only (chJet = 1), as in ALICE (arXiv:2105.04890);
// the neutral V0s do not enter the jets but are matched to them by the distance
// R(V0, jet) in eta-phi. Holes (status -1) are subtracted.
//
// variables: pt ... V0s with R(V0, jet) < jetR as a function of the V0 pT,
//                   per jet and per eta-phi area pi*jetR^2
//            r  ... V0s as a function of R(V0, jet), per jet
class V0InJet : public AnalysisModuleStandard
{
private:
  // Allows the registration of the module so that it is available to be used by the Analysis framework.
  static RegisterAnalysisModule<V0InJet> reg;
  const std::string name;

  const std::vector<int> pids = {310, 3122, -3122};
  const std::vector<std::string> pid_names = {"K0S", "Lambda", "AntiLambda"};

  // V0s in the current event
  std::vector<std::shared_ptr<Particle>> v0_list;
  std::vector<int> v0_species;

  void FeedParticle(std::shared_ptr<Particle> p);
  void ClearFedParticles();

  int ReadOptionParametersFromXML();
  std::string GetParamsTag(int i) { return pid_names[i]; }

  void SetObservable(int i_tag_particle, fastjet::PseudoJet jet,
                     std::vector<std::shared_ptr<Particle>> particle_list,
                     int ir, int ijp, int ijr);

  void CombineHist(int iv, int ir, int ijp, int ijr, int ipp, int ipr, int ip);

public:
  V0InJet(std::string name_in = "V0InJet");
  ~V0InJet();
  std::string Name() { return name; }
};

#endif // V0INJET_H
