"""Material name -> density and nuclides for OpenMC.

Looked up in the document's Materials/Elements/Isotopes groups first, then in
Resources/Geant4Materials.xml and ReactorMaterials.xml, so designs that are
not GDML documents can use G4_* names too.

A GDML material is made of either
    composite  n = number of atoms of that element in the formula
    fraction   n = fraction by weight
and an element of isotopes by atom fraction.  Which one it is follows from
the object's class, not from the material's "formula" property: every G4_*
material has that.  Amounts are read from the property n; the number in the
label is rounded and changed by FreeCAD to keep labels unique.
"""

import os
import re
import xml.etree.ElementTree as ET

RESOURCES = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                         "Resources")

_DENSITY = {"g/cm3": 1.0, "g/cc": 1.0, "mg/cm3": 1e-3, "kg/m3": 1e-3,
            "g/m3": 1e-6, "": 1.0}
VACUUM = 1e-20       # g/cm3 and below is written as void


class MaterialError(ValueError):
    pass


class Material:
    def __init__(self, name, density, nuclides, temperature=None):
        self.name, self.density = name, density
        self.nuclides = nuclides            # {name: atom fraction}
        self.temperature = temperature      # K or None


def _isotopeTable():
    """{symbol: {nuclide: atom fraction}}, {nuclide: g/mol}"""
    abundance, mass = {}, {}
    path = os.path.join(RESOURCES, "Isotopic_abundances.csv")
    with open(path, encoding="utf-8") as f:
        for line in f:
            w = line.split()
            if not w or w[0].startswith("#"):
                continue
            abundance[w[1]] = {}
            for i in range(3, len(w) - 2, 3):
                mass[w[i]] = float(w[i + 1])
                if float(w[i + 2]) > 0:
                    abundance[w[1]][w[i]] = float(w[i + 2])
    return abundance, mass


def _plain(name):
    return name.replace("-", "_")


class Library:
    """available: nuclides in the user's cross section library, or None when
    it is not known."""

    def __init__(self, doc=None, available=None):
        self.doc, self.available = doc, available
        self.abundance, self.mass = _isotopeTable()
        self.notes = []
        self._doc = {"Materials": {}, "Elements": {}, "Isotopes": {}}
        self._xml = {"material": {}, "element": {}}
        for name in ("Geant4Materials.xml", "ReactorMaterials.xml"):
            for item in ET.parse(os.path.join(RESOURCES, name)).iter():
                if item.tag in self._xml:
                    self._xml[item.tag].setdefault(item.get("name"), item)
        if doc is not None:
            for name, index in self._doc.items():
                group = doc.getObject(name)
                if group is not None:
                    self._index(group, index)

    def _index(self, group, index):
        for o in getattr(group, "Group", []) or []:
            kind = type(getattr(o, "Proxy", None)).__name__
            if kind in ("GDMLfraction", "GDMLcomposite"):
                continue
            for key in (getattr(o, "name", None), o.Label):
                if isinstance(key, str) and key:
                    index.setdefault(key, o)
            self._index(o, index)

    @staticmethod
    def _find(index, name):
        if name in index:
            return index[name]
        for key, value in index.items():
            if key is not None and _plain(key) == _plain(name):
                return value
        return None

    # every definition is reduced to (kind, [(reference, amount)])
    def _parts(self, item):
        parts = []
        if isinstance(item, ET.Element):
            kind = "composite" if item.find("composite") is not None \
                else "fraction"
            parts = [(c.get("ref"), float(c.get("n")))
                     for c in item.findall(kind)]
            return kind, parts
        kind = None
        for c in getattr(item, "Group", []) or []:
            k = type(getattr(c, "Proxy", None)).__name__
            if k not in ("GDMLfraction", "GDMLcomposite"):
                continue
            kind = k[4:]
            parts.append((c.Label.split(" :")[0].strip(), float(c.n)))
        return kind, parts

    def _nuclideMass(self, nuclide):
        if nuclide in self.mass:
            return self.mass[nuclide]
        m = re.match(r"[A-Z][a-z]?(\d+)", nuclide)
        if not m:
            raise MaterialError(f"unknown nuclide {nuclide}")
        return float(m.group(1))

    def _byWeight(self, atoms):
        """{nuclide: atoms} -> {nuclide: weight fraction}, total atoms mass"""
        w = {k: v * self._nuclideMass(k) for k, v in atoms.items()}
        total = sum(w.values())
        if total <= 0:
            raise MaterialError("no nuclides")
        return {k: v / total for k, v in w.items()}

    def _element(self, name):
        """{nuclide: atom fraction} (sum 1) or None"""
        item = self._find(self._doc["Elements"], name)
        if item is None:
            item = self._find(self._xml["element"], name)
        symbol = None
        if item is not None:
            kind, parts = self._parts(item)
            if parts:
                total = sum(n for _, n in parts)
                return {self._nuclide(ref): n / total for ref, n in parts}
            symbol = item.get("formula") if isinstance(item, ET.Element) \
                else getattr(item, "formula", None)
        for s in (symbol, name[:-8] if name.endswith("_element") else name):
            natural = self.abundance.get(s)
            if natural:
                total = sum(natural.values())
                return {k: v / total for k, v in natural.items()}
        return None

    @staticmethod
    def _nuclide(name):
        name = {"D2": "H2", "T3": "H3", "D": "H2", "T": "H3"}.get(name, name)
        m = re.match(r"^([A-Z][a-z]?)[-_]?(\d+)(m\d*)?$", name)
        if not m:
            raise MaterialError(f"cannot read isotope name '{name}'")
        state = m.group(3)
        return m.group(1) + m.group(2) + \
            ("_" + (state if state[1:] else "m1") if state else "")

    def _weights(self, name, depth=0):
        """{nuclide: weight fraction} of a material or element"""
        if depth > 20:
            raise MaterialError(f"{name} is defined in terms of itself")
        item = self._find(self._doc["Materials"], name)
        if item is None:
            item = self._find(self._xml["material"], name)
        if item is not None:
            kind, parts = self._parts(item)
            if parts:
                if kind == "composite":
                    atoms = {}
                    for ref, n in parts:
                        element = self._element(ref)
                        if element is None:
                            raise MaterialError(
                                f"{name}: unknown element {ref}")
                        for k, v in element.items():
                            atoms[k] = atoms.get(k, 0.0) + n * v
                    return self._byWeight(atoms)
                total = sum(n for _, n in parts)
                if abs(total - 1.0) > 0.01:
                    self.notes.append(f"{name}: weight fractions add up to "
                                      f"{total:.4g}; normalised")
                out = {}
                for ref, n in parts:
                    for k, v in self._weights(ref, depth + 1).items():
                        out[k] = out.get(k, 0.0) + n / total * v
                return out
            z = item.get("Z") if isinstance(item, ET.Element) \
                else getattr(item, "Z", None)
            if z:
                symbol = [s for i, s in enumerate(self.abundance, 1)
                          if i == int(float(z))]
                if symbol:
                    return self._byWeight(self._element(symbol[0]))
        element = self._element(name)
        if element is not None:
            return self._byWeight(element)
        raise MaterialError(f"no definition of material or element '{name}'")

    def _adapt(self, atoms):
        """Swap in what the cross section library has."""
        out = dict(atoms)

        def move(a, b):
            n = out.pop(a)
            out[b] = out.get(b, 0.0) + n
            self.notes.append(f"{a} written as {b}")

        if self.available is None:
            # O18 and Ta180m are missing from most libraries: 0.2 % and
            # 0.012 % of the element
            if "O18" in out and "O16" in out:
                move("O18", "O16")
            for k in ("Ta180", "Ta180_m1"):
                if k in out and "Ta181" in out:
                    move(k, "Ta181")
            return out
        for k in list(out):
            if k in self.available:
                continue
            symbol = re.match(r"[A-Z][a-z]?", k).group(0)
            if symbol + "0" in self.available:
                move(k, symbol + "0")
                continue
            if k + "_m1" in self.available and k == "Ta180":
                move(k, k + "_m1")
                continue
            others = [o for o in out if o != k and o in self.available
                      and re.match(r"[A-Z][a-z]?", o).group(0) == symbol]
            if others and out[k] < 0.02 * sum(out[o] for o in others):
                move(k, max(others, key=lambda o: out[o]))
            else:
                self.notes.append(f"{k} is not in the cross section library")
        return out

    def material(self, name):
        """Material, or None for vacuum.  Raises MaterialError."""
        item = self._find(self._doc["Materials"], name)
        temperature = None
        if item is not None:
            density = float(getattr(item, "Dvalue", 0) or 0)
            unit = str(getattr(item, "Dunit", "g/cm3") or "g/cm3")
            if hasattr(item, "Tvalue"):
                temperature = float(item.Tvalue)
                unitT = str(getattr(item, "Tunit", "K"))[:1].upper()
                if unitT == "C":
                    temperature += 273.15
                elif unitT == "F":
                    temperature = 273.15 + (temperature - 32) * 5 / 9
        else:
            item = self._find(self._xml["material"], name)
            if item is None:
                raise MaterialError(f"no definition of material '{name}'")
            d = item.find("D")
            density = float(d.get("value")) if d is not None else 0.0
            unit = d.get("unit", "g/cm3") if d is not None else "g/cm3"
        if unit not in _DENSITY:
            raise MaterialError(f"{name}: density unit '{unit}' not known")
        density *= _DENSITY[unit]
        if density < VACUUM:
            return None
        weights = self._weights(name)
        atoms = {k: w / self._nuclideMass(k) for k, w in weights.items()}
        total = sum(atoms.values())
        atoms = self._adapt({k: v / total for k, v in atoms.items() if v > 0})
        return Material(name, density, atoms, temperature)


def nuclidesInLibrary(path):
    """Nuclides listed in a cross_sections.xml, or None."""
    try:
        root = ET.parse(path).getroot()
    except Exception:
        return None
    out = set()
    for lib in root.iter("library"):
        if lib.get("type") == "neutron":
            out |= set(lib.get("materials", "").split())
    return out or None
