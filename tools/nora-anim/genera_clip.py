"""Genera le clip del ritratto animato di Nora con LivePortrait (open source), una volta sola.

Gira su uno Space pubblico di Hugging Face con GPU gratuita (ZeroGPU): niente GPU in locale, costo zero.
Il volto (characters/nora/volto.jpg) viene mosso seguendo un breve video "guida" con un'espressione
(sorriso, occhiolino...). Le clip finiscono in apps/api/characters/nora/clips/ e l'app le mostra nel ritratto.

Uso (da Windows, nella cartella del repo):
    py -m venv %TEMP%\\nora-anim
    %TEMP%\\nora-anim\\Scripts\\pip install gradio_client
    %TEMP%\\nora-anim\\Scripts\\python tools\\nora-anim\\genera_clip.py guida1.mp4 guida2.mp4 ...

Ogni video guida: volto frontale, pochi secondi, quadrato. Va bene anche un tuo video col telefono.
Il nome della clip è quello del file guida. Poi riconvertire per il web:
    ffmpeg -i out.mp4 -an -c:v libx264 -crf 22 -pix_fmt yuv420p -movflags +faststart clip.mp4

Le prime clip (17/12/2026) usano i video guida d'esempio di LivePortrait (d0, d14, d16, d19), Space
innoai/LivePortrait: quello ufficiale KlingTeam/LivePortrait chiede 6 minuti di GPU, oltre la quota gratuita.
Licenza: codice LivePortrait MIT; il rilevatore volti InsightFace è solo per uso non commerciale (ok per uso personale).
"""
import os
import shutil
import sys
from pathlib import Path

from gradio_client import Client, handle_file

SPACE = os.environ.get("SPACE", "innoai/LivePortrait")
ROOT = Path(__file__).resolve().parents[2]
FACE = ROOT / "apps/api/characters/nora/volto.jpg"
OUT = ROOT / "apps/api/characters/nora/clips"


def main(guides: list[str]) -> None:
    client = Client(SPACE)
    OUT.mkdir(parents=True, exist_ok=True)
    for g in guides:
        # Parametri: volto, video guida, ritaglio del volto, movimento relativo, reincolla sulla foto intera
        result = client.predict(handle_file(str(FACE)), {"video": handle_file(g)}, True, True, True,
                                api_name="/gpu_wrapped_execute_video")
        video = result[0]["video"] if isinstance(result[0], dict) else result[0]
        dest = OUT / f"{Path(g).stem}-raw.mp4"
        shutil.copy(video, dest)
        print("ok", dest)


if __name__ == "__main__":
    main(sys.argv[1:])
