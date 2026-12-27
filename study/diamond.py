"""Exact synthetic propagation model and an outcome scorer for five coded outputs."""
from fractions import Fraction
from itertools import product

NODES = ("source", "left", "right", "join", "terminal")
EDGES = (("source", "left"), ("source", "right"), ("left", "join"),
         ("right", "join"), ("join", "terminal"))


def score_nodes(labels):
    """One lineage. True = affected, False = unaffected, None = unobserved."""
    if set(labels) != set(NODES) or any(x is not None and type(x) is not bool
                                      for x in labels.values()):
        raise ValueError("supply a boolean or None for each named node")
    observed = sum(x is True for x in labels.values())
    missing = sum(x is None for x in labels.values())
    return {"debt_min": observed, "debt_max": observed + missing,
            "missing": missing, "terminal_error": labels["terminal"]}


def _probabilities(*values):
    if not all(type(x) in (Fraction, int) and 0 <= x <= 1 for x in values):
        raise ValueError("use exact probabilities between 0 and 1")


def _placement(at):
    if at not in ("source", "join"):
        raise ValueError("place the intervention at source or join")


def predict(p, q, s, at, bypass=0):
    """Return expected affected outputs and probability of terminal error."""
    _probabilities(p, q, s, bypass)
    _placement(at)
    j = 1 - (1 - q ** 2) ** 2
    upstream = 1 + 2 * q
    root = p * (1 - s if at == "source" else 1)
    merge = p * (1 - s) * j
    terminal = root * bypass + (1 - bypass) * merge * q
    return root * upstream + merge + terminal, terminal


def enumerate_worlds(p, q, s, at, bypass=0):
    """Enumerate open edges and compute reachability in topological order."""
    _probabilities(p, q, s, bypass)
    _placement(at)
    mass = debt = terminal = 0
    graph = EDGES + ((("source", "terminal"),) if bypass else ())
    for origin, correction, *edges in product((False, True), repeat=2 + len(graph)):
        weight = (p if origin else 1 - p) * (s if correction else 1 - s)
        removed = at if correction else None
        reached = {"source"} if origin and removed != "source" else set()
        for (start, end), live in zip(graph, edges):
            rate = bypass if (start, end) == ("source", "terminal") else q
            weight *= rate if live else 1 - rate
            if live and start in reached and end != removed:
                reached.add(end)
        mass += weight
        observation = score_nodes({node: node in reached for node in NODES})
        debt += weight * observation["debt_min"]
        terminal += weight * observation["terminal_error"]
    if mass != 1:
        raise ArithmeticError("world probabilities must sum to one")
    return debt, terminal


if __name__ == "__main__":
    print("Synthetic calculation only. No model observations.")
    print("placement efficacy expected_affected_outputs terminal_error_probability")
    p, q = Fraction(2, 5), Fraction(3, 4)
    for at, s in [("source", Fraction(2, 5)), ("join", Fraction(2, 5)),
                  ("join", Fraction(4, 5))]:
        result = enumerate_worlds(p, q, s, at)
        if result != predict(p, q, s, at):
            raise ArithmeticError("formula disagrees with enumeration")
        print(at, s, *result)
    results = [enumerate_worlds(p, q, Fraction(2, 5), at, Fraction(1, 4))
               for at in ("source", "join")]
    print("Bypass 1/4, equal efficacy 2/5, join minus source:",
          *(late - early for early, late in zip(*results)))
