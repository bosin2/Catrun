import subprocess, numpy as np, os
SR = 48000
def load(path, sr=SR, ch=1):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', str(ch), '-ar', str(sr), '-'],
                         capture_output=True, check=True).stdout
    a = np.frombuffer(raw, dtype=np.float32).copy()
    return a.reshape(-1, ch) if ch > 1 else a
def save(path, x, sr=SR):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    x = np.asarray(x, dtype=np.float32)
    ch = 1 if x.ndim == 1 else x.shape[1]
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ac', str(ch), '-ar', str(sr), '-i', '-',
                    '-c:a', 'pcm_s16le', path], input=x.astype(np.float32).tobytes(), check=True)
def env_db(x, sr=SR, win=0.05):
    if x.ndim > 1: x = x.mean(1)
    n = int(sr * win); m = len(x) // n
    r = np.sqrt((x[:m*n].reshape(m, n) ** 2).mean(1) + 1e-12)
    return 20 * np.log10(r)
