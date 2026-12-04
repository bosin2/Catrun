"""Narrow loader for the ending audio writer; owns fresh sequence/audio roots only."""
import runpy
import unreal
from pathlib import Path
script = Path(unreal.Paths.project_dir()).resolve() / 'Scripts/CatAudioDirector/Ending20261203/author_audio_sequences.py'
runpy.run_path(str(script), run_name='__main__')
