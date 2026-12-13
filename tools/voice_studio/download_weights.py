"""Resume large model files in bounded ranges and publish only verified weights."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
from pathlib import Path
import shutil
import subprocess


CHUNK_BYTES = 32 * 1024 * 1024
WORKERS = 12


def download_range(url, start, end, path):
    size = end - start + 1
    if path.is_file() and path.stat().st_size > size:
        path.unlink()
    for _ in range(5):
        received = path.stat().st_size if path.is_file() else 0
        if received == size:
            return
        offset = start + received
        result = subprocess.run(
            ['curl.exe', '--fail', '--location', '--silent', '--show-error',
             '--connect-timeout', '10', '--max-time', '65', '--proto', '=https',
             '--proto-redir', '=https', '--max-filesize', str(size - received),
             '--range', f'{offset}-{end}', '--write-out', '\n%{http_code} %header{content-range}',
             '--output', '-', url],
            capture_output=True,
        )
        body, _, trailer = result.stdout.rpartition(b'\n')
        expected = f'206 bytes {offset}-{end}/'.encode()
        if trailer.startswith(expected) and 0 < len(body) <= size - received:
            with path.open('ab') as output:
                output.write(body)
            if received + len(body) == size:
                return
    detail = result.stderr.decode(errors='replace').strip()
    raise RuntimeError(f'Model download interrupted at bytes {start}–{end}. Run setup again. {detail}')


def download_weight(url, destination, size, sha256):
    if destination.is_file() and destination.stat().st_size == size:
        with destination.open('rb') as existing:
            if hashlib.file_digest(existing, 'sha256').hexdigest() == sha256:
                return

    destination.parent.mkdir(parents=True, exist_ok=True)
    parts = destination.with_name(f'{destination.name}.{sha256}.parts')
    parts.mkdir(exist_ok=True)
    starts = range(0, size, CHUNK_BYTES)
    paths = [parts / str(start) for start in starts]
    print(f'Downloading {destination.name} ({size / 1024**3:.2f} GiB)', flush=True)
    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        downloads = [executor.submit(download_range, url, start, min(start + CHUNK_BYTES, size) - 1, path)
                     for start, path in zip(starts, paths)]
        try:
            for done, future in enumerate(as_completed(downloads), start=1):
                future.result()
                if done % 4 == 0 or done == len(downloads):
                    print(f'{destination.name}: {done}/{len(downloads)} ranges downloaded', flush=True)
        except BaseException:
            executor.shutdown(cancel_futures=True)
            raise

    staging = Path(str(parts) + '.joining')
    with staging.open('wb') as output:
        for path in paths:
            with path.open('rb') as source:
                shutil.copyfileobj(source, output, 4 * 1024 * 1024)
    with staging.open('rb') as output:
        verified = hashlib.file_digest(output, 'sha256').hexdigest() == sha256
    if verified:
        staging.replace(destination)
    else:
        staging.unlink()
    for path in paths:
        path.unlink()
    parts.rmdir()
    if not verified:
        raise RuntimeError(f'Checksum mismatch for {destination.name}. Run setup to redownload it.')
