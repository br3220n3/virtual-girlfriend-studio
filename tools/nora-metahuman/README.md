# Nora MetaHuman → GLB per il tab Aspetto

Il file `apps/web/public/models/nora-metahuman.glb` nasce così (PC con Unreal 5.9 e Blender 5.3):

1. **Unreal** (progetto `C:\Progetti\NoraMH`): MetaHuman Creator → Nora → *Assemble* (UE Optimized, Medium),
   poi *Save All* ed export FBX di corpo, viso e vestiti in `Content\Metahuman`.
2. **Texture e capelli** da Unreal, senza aprire l'editor:

   ```
   UnrealEditor-Cmd.exe C:\Progetti\NoraMH\NoraMH\NoraMH.uproject -run=pythonscript -script=esporta_ue.py -unattended -nullrhi
   ```

   Esporta in `C:\Progetti\NoraMH\export_web` le texture (pelle, occhi, denti, atlas dei capelli) e le schede dei capelli.
3. **Blender** unisce tutto, toglie scheletro e LOD, riduce le texture (viso 2048, corpo 1024) e scrive il GLB:

   ```
   blender -b --factory-startup -P crea_glb.py
   blender -b --factory-startup C:\Progetti\NoraMH\export_web\nora_web.blend -P anteprima.py
   ```

   `anteprima.py` salva tre render di controllo (`prev_*.png`).

Risultato attuale: circa 63 mila triangoli, 3,3 MB. È un modello fisso (posa ad A, senza animazioni).
Licenza: dal MetaHuman 5.6 i MetaHuman si possono usare anche fuori da Unreal (licenza MetaHuman di Epic).

## Ritocchi sul GLB (senza Blender)

Le schede delle sopracciglia a tinta unita sembravano blocchi arancioni: ora le sopracciglia sono dipinte nella
texture del viso e la mesh delle schede è tolta. I capelli prendono il colore del cuoio capelluto dipinto, così
non si vede lo stacco tra "calotta" e ciocche.

```
python ritocchi_glb_sopracciglia.py nora.glb tmp.glb
python ritocchi_glb_capelli.py tmp.glb nora-metahuman.glb
```

(servono `pygltflib`, `scipy`, `pillow`, `numpy`)
