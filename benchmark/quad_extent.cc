// G4QuadrangularFacet::Extent() returns 0 for a facet on the negative side.
// Build: g++ quad_extent.cc $(geant4-config --cflags --libs) -o quad_extent
#include "G4QuadrangularFacet.hh"
#include "G4TessellatedSolid.hh"
#include "G4TriangularFacet.hh"
#include "Randomize.hh"

#include <chrono>
#include <cmath>
#include <cstdio>

// A torus (R = 50, r = 10 mm) of 48 x 24 flat quads, or twice as many triangles
G4TessellatedSolid* Torus(G4bool quads)
{
  const G4int nu = 48, nv = 24;
  auto p = [&](G4int i, G4int j) {
    const G4double a = CLHEP::twopi * (i % nu) / nu, b = CLHEP::twopi * (j % nv) / nv;
    const G4double rho = 50. + 10. * std::cos(b);
    return G4ThreeVector(rho * std::cos(a), rho * std::sin(a), 10. * std::sin(b));
  };
  auto solid = new G4TessellatedSolid(quads ? "quads" : "triangles");
  for (G4int i = 0; i < nu; ++i) {
    for (G4int j = 0; j < nv; ++j) {
      const auto a = p(i, j), b = p(i + 1, j), c = p(i + 1, j + 1), d = p(i, j + 1);
      if (quads) {
        solid->AddFacet(new G4QuadrangularFacet(a, b, c, d, ABSOLUTE));
      }
      else {
        solid->AddFacet(new G4TriangularFacet(a, b, c, ABSOLUTE));
        solid->AddFacet(new G4TriangularFacet(a, c, d, ABSOLUTE));
      }
    }
  }
  solid->SetSolidClosed(true);
  return solid;
}

int main()
{
  const G4ThreeVector a(-9, 0, 0), b(-8, 0, 0), c(-8, 1, 0), d(-9, 1, 0), x(1, 0, 0);
  std::printf("Extent along +x of a facet from x = -9 to x = -8 mm (expected -8):\n");
  std::printf("  G4QuadrangularFacet %g\n", G4QuadrangularFacet(a, b, c, d, ABSOLUTE).Extent(x));
  std::printf("  G4TriangularFacet   %g\n", G4TriangularFacet(a, b, c, ABSOLUTE).Extent(x));

  auto random = [] {
    return 62. * G4ThreeVector(2 * G4UniformRand() - 1, 2 * G4UniformRand() - 1,
                               2 * G4UniformRand() - 1);
  };
  for (G4bool quads : {true, false}) {
    auto solid = Torus(quads);
    CLHEP::HepRandom::setTheSeed(7);
    double time = 0, sum = 0;
    int n = 0;
    while (n < 20000) {
      const auto from = random();
      const auto dir = (random() - from).unit();
      if (solid->Inside(from) != kOutside) continue;
      const auto t0 = std::chrono::steady_clock::now();
      const G4double dist = solid->DistanceToIn(from, dir);
      time += std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count();
      if (dist < kInfinity) sum += dist;
      ++n;
    }
    std::printf("%-9s %4d facets: DistanceToIn(p,v) %6.2f us, sum of distances %.6g mm\n",
                solid->GetName().c_str(), solid->GetNumberOfFacets(), time / n, sum);
  }
}
