(* Controlled exception: a source copy reaches the terminal outside the join.
   p is the seed probability, q a regular edge probability, h the copy probability.
   A successful correction with probability s removes its node before transmission. *)
Module[{p, q, h, s, j, net, loss, target, params, worlds, answers},
  j = 1 - (1 - q^2)^2;
  worlds = Tuples[{0, 1}, 8];
  net[bits_, early_] := Module[
    {start, fix, a, b, c, d, t, copy, weight, root, x, y, merge, err},
    {start, fix, a, b, c, d, t, copy} = bits;
    weight = Times @@ MapThread[If[#1 == 1, #2, 1 - #2] &,
      {bits, {p, s, q, q, q, q, q, h}}];
    root = start If[early, 1 - fix, 1];
    x = root a;
    y = root b;
    merge = Max[x c, y d] If[early, 1, 1 - fix];
    err = Max[merge t, root copy];
    weight {root + x + y + merge + err, err}
  ];
  loss[early_] := Total[net[#, early] & /@ worlds];
  answers = Expand[loss[False] - loss[True]];
  target = p s {1 + 2 q + h, h};
  params = {p -> 2/5, q -> 3/4, s -> 2/5, h -> 1/4};
  <|"worldsPerPolicy" -> Length[worlds], "residual" -> Expand[answers - target],
    "lateMinusEarly" -> (answers /. params)|>
]
