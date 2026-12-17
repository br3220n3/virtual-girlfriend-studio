# Corpo 3D di Nora (MakeHuman, CC0)

`apps/web/public/models/nora-body.{json,bin}` nascono da qui. Per rigenerarli:

1. `pip download --no-deps makehuman==1.3.2` e estrai `makehuman/data/targets.npz` dalla wheel
2. dal repo github.com/makehumancommunity/makehuman prendi `makehuman/data/3dobjs/base.obj` e `makehuman/data/rigs/default_weights.mhw`
3. `python build.py <cartella makehuman/data> <targets.npz> ../../apps/web/public/models`

Gli asset MakeHuman (mesh, target, pesi) sono CC0 1.0. Il viso di base è ritoccato con target di MakeHuman
(zigomi, labbra, naso) e i dettagli anatomici sono appiattiti: il modello è sempre vestito.
