(* One source error, one attempted correction, five open/closed edges.
   Each policy returns {affected nodes, terminal error}. All inputs synthetic. *)
Module[{p, q, s, e, l, j, a, b, early, late, worlds, outcome, exact, diff, values},
  j = 1 - (1 - q^2)^2;
  a = 1 + 2 q;
  b = (1 + q) j;
  early = p (1 - e) {a + b, q j};
  late = p {a + (1 - l) b, (1 - l) q j};
  worlds = Tuples[{0, 1}, 7];
  outcome[bits_, atSource_] := Module[
    {origin, fix, left, right, u, v, tail, root, x, y, merge, end, prob},
    {origin, fix, left, right, u, v, tail} = bits;
    prob = Times @@ MapThread[If[#1 == 1, #2, 1 - #2] &,
      {bits, {p, s, q, q, q, q, q}}];
    root = origin If[atSource, 1 - fix, 1];
    x = root left;
    y = root right;
    merge = Max[x u, y v] If[atSource, 1, 1 - fix];
    end = merge tail;
    prob {root + x + y + merge + end, end}
  ];
  exact[atSource_] := Total[outcome[#, atSource] & /@ worlds];
  diff = {Expand[(exact[True] /. s -> e) - early],
          Expand[(exact[False] /. s -> l) - late]};
  values = {p -> 2/5, q -> 3/4, e -> 2/5, l -> 4/5};
  <|"worldsPerPolicy" -> Length[worlds], "residuals" -> diff,
    "equalEfficacyLateMinusEarly" -> Factor[(late - early) /. l -> e],
    "equalCase" -> ({early, late /. l -> e} /. values),
    "strongerLateCase" -> ({early, late} /. values),
    "strongerLateDecimal" -> N[{early, late} /. values, 10],
    "breakEvenLate" -> (e (a + b)/b /. values)|>
]
