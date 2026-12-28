"""Theme colors from the thumbnail. Brightness is capped so white text stays readable."""
import colorsys, io, ssl, urllib.request, zlib
import certifi
from PIL import Image

FALLBACK = ['#4f46e5', '#059669', '#0f766e', '#7c3aed', '#be123c', '#475569']


def seed_color(video_id):
    try:
        url = f'https://i.ytimg.com/vi/{video_id}/mqdefault.jpg'
        context = ssl.create_default_context(cafile=certifi.where())
        with urllib.request.urlopen(url, timeout=8, context=context) as r:
            img = Image.open(io.BytesIO(r.read())).convert('RGB').resize((32, 32))
        small = img.quantize(8).convert('RGB')

        def score(entry):
            count, rgb = entry
            _, s, v = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
            return count * (.1 + s * v)

        rgb = max(small.getcolors(1024), key=score)[1]
        return '#%02x%02x%02x' % rgb
    except Exception:
        # hash fallback: same video, same color
        return FALLBACK[zlib.crc32(video_id.encode()) % len(FALLBACK)]


def tokens(seed):
    rgb = [int(seed[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    h, s, _ = colorsys.rgb_to_hsv(*rgb)

    def make(sat, val):
        return [*colorsys.hsv_to_rgb(h, min(s, sat), val), 1]

    return {'bg': make(.7, .13), 'card': make(.65, .24), 'accent': make(.85, .5)}
