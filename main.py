import os, re, json, threading, uuid
import certifi
os.environ['SSL_CERT_FILE'] = certifi.where()
from kivy.animation import Animation
from kivy.app import App
from kivy.properties import ColorProperty
import theme
from kivy.clock import Clock, mainthread
from kivy.core.text import LabelBase, DEFAULT_FONT
from kivy.core.clipboard import Clipboard
from kivy.lang import Builder
from kivy.metrics import sp
from kivy.utils import platform
from kivy.uix.boxlayout import BoxLayout
import yt_dlp

ANDROID = platform == 'android'
MAX_ACTIVE = 2
HEIGHTS = [2160, 1440, 1080, 720, 480, 360, 240, 144]
FORMATS = {
    'Best video': 'best[vcodec!=none][acodec!=none]',
    'Audio (M4A)': 'bestaudio[ext=m4a]/bestaudio',
}

ICON_FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'MaterialIcons-Regular.ttf')


# Google Sans as the default font for all text
TEXT_FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'GoogleSans.ttf')
if os.path.exists(TEXT_FONT):
    LabelBase.register(DEFAULT_FONT, TEXT_FONT)


def label(code, text):
    if not os.path.exists(ICON_FONT):
        return text
    return f'[font={ICON_FONT}][size={int(sp(20))}]{chr(code)}[/size][/font]\n{text}'


KV = '''
<Btn@Button>:
    background_normal: ''
    background_color: app.accent
    bold: True
    markup: True
    halign: 'center'
    font_size: '11sp'
<Row>:
    orientation: 'vertical'
    size_hint_y: None
    height: '140dp'
    padding: '8dp'
    spacing: '4dp'
    canvas.before:
        Color:
            rgba: self.tint
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(16)]
    Label:
        id: title
        text_size: self.width, None
        shorten: True
    ProgressBar:
        id: bar
        max: 100
        size_hint_y: None
        height: '12dp'
    Label:
        id: info
        font_size: '12sp'
        text_size: self.width, None
        shorten: True
    BoxLayout:
        size_hint_y: None
        height: '48dp'
        spacing: '6dp'
        Btn:
            id: action
            on_release: app.action(root.key)
        Btn:
            text: app.label(0xe872, 'Remove')
            background_color: .25, .25, .28, 1
            on_release: app.remove(root.key)

BoxLayout:
    orientation: 'vertical'
    padding: '12dp'
    spacing: '8dp'
    canvas.before:
        Color:
            rgba: app.bg
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: 'TubeSaver'
        font_size: '26sp'
        bold: True
        size_hint_y: None
        height: '48dp'
    TextInput:
        id: url
        hint_text: 'Video or playlist link'
        multiline: False
        size_hint_y: None
        height: '48dp'
    BoxLayout:
        size_hint_y: None
        height: '48dp'
        spacing: '8dp'
        Btn:
            text: app.label(0xe14f, 'Paste')
            on_release: app.paste()
        Spinner:
            id: quality
            text: '1080p'
            values: app.qualities
        Btn:
            text: app.label(0xe8b6, 'Check')
            on_release: app.check()
        Btn:
            text: app.label(0xe2c4, 'Download')
            on_release: app.add()
    Label:
        id: status
        size_hint_y: None
        height: '28dp'
        font_size: '13sp'
    ScrollView:
        BoxLayout:
            id: rows
            orientation: 'vertical'
            size_hint_y: None
            height: self.minimum_height
            spacing: '8dp'
'''


def merge(video, audio, out):
    # No FFmpeg: Android MediaMuxer merges without re-encoding
    from jnius import autoclass
    Extractor = autoclass('android.media.MediaExtractor')
    Muxer = autoclass('android.media.MediaMuxer')
    Info = autoclass('android.media.MediaCodec$BufferInfo')
    buf = autoclass('java.nio.ByteBuffer').allocateDirect(8 * 1024 * 1024)
    muxer = Muxer(out, 1 if out.endswith('.webm') else 0)
    tracks = []
    for path, kind in ((video, 'video/'), (audio, 'audio/')):
        ex = Extractor()
        ex.setDataSource(path)
        for i in range(ex.getTrackCount()):
            fmt = ex.getTrackFormat(i)
            if fmt.getString('mime').startswith(kind):
                ex.selectTrack(i)
                tracks.append((ex, muxer.addTrack(fmt)))
                break
    if len(tracks) != 2:
        raise RuntimeError('No track found to merge')
    muxer.start()
    info = Info()
    for ex, track in tracks:
        while True:
            size = ex.readSampleData(buf, 0)
            if size < 0:
                break
            info.set(0, size, ex.getSampleTime(), ex.getSampleFlags() & 1)
            muxer.writeSampleData(track, buf, info)
            ex.advance()
        ex.release()
    muxer.stop()
    muxer.release()


class Stop(Exception):
    pass


class Row(BoxLayout):
    key = ''
    tint = ColorProperty([.15, .15, .18, 1])


class TubeSaver(App):
    title = 'TubeSaver'
    icon = 'icon.png'
    bg = ColorProperty([.07, .07, .08, 1])
    accent = ColorProperty([.75, .1, .15, 1])
    qualities = [f'{h}p' for h in HEIGHTS] + list(FORMATS)

    def label(self, code, text):
        return label(code, text)

    def build(self):
        self.items, self.rows, self.stops, self.active = {}, {}, set(), set()
        self.colors = {}
        self.db = os.path.join(self.user_data_dir, 'downloads.json')
        self.folder = os.path.join(self.user_data_dir, 'files')
        os.makedirs(self.folder, exist_ok=True)
        return Builder.load_string(KV)

    def on_start(self):
        if ANDROID:
            from android.permissions import request_permissions, Permission
            request_permissions([Permission.WRITE_EXTERNAL_STORAGE])
        try:
            with open(self.db) as f:
                saved = json.load(f)
        except (OSError, ValueError):
            saved = {}
        for key, item in saved.items():
            if item['state'] in ('downloading', 'queued'):
                item['state'] = 'paused'
            self.show(key, item)
        Clock.schedule_interval(self.tick, .5)

    def on_pause(self):
        return True

    def save(self):
        with open(self.db, 'w') as f:
            json.dump({k: dict(v) for k, v in self.items.items()}, f)

    # colors cached by video ID
    def colorize(self, video_id, key=None, hero=False):
        def work():
            seed = self.colors.get(video_id) or theme.seed_color(video_id)
            self.apply_theme(video_id, seed, key, hero)
        threading.Thread(target=work, daemon=True).start()

    @mainthread
    def apply_theme(self, video_id, seed, key, hero):
        self.colors[video_id] = seed
        t = theme.tokens(seed)
        if key in self.rows:
            self.items[key]['color'] = seed
            Animation(tint=t['card'], d=.35).start(self.rows[key])
            self.save()
        if hero:
            Animation(bg=t['bg'], accent=t['accent'], d=.35).start(self)

    def status(self, text):
        self.root.ids.status.text = text

    def paste(self):
        self.root.ids.url.text = Clipboard.paste().strip()

    def check(self):
        url = self.root.ids.url.text.strip()
        if not url.startswith('http'):
            return self.status('Enter a valid link')
        self.status('Checking qualities...')
        threading.Thread(target=self.formats, args=(url,), daemon=True).start()

    def formats(self, url):
        try:
            with yt_dlp.YoutubeDL({'quiet': True, 'noplaylist': True,
                                   'extract_flat': 'in_playlist'}) as ydl:
                data = ydl.extract_info(url, download=False)
            found = {f['height'] for f in data.get('formats', [])
                     if f.get('height') and f.get('vcodec') != 'none'
                     and f.get('ext') in ('mp4', 'webm')
                     and f.get('vcodec', '').startswith(('avc1', 'vp'))}
            self.set_qualities(sorted(found, reverse=True))
            if data.get('id'):
                self.colorize(data['id'], hero=True)
        except Exception as e:
            self.set_status(str(e)[:80])

    @mainthread
    def set_qualities(self, heights):
        if not heights:
            return self.status('Quality list not found, choose manually')
        spinner = self.root.ids.quality
        spinner.values = [f'{h}p' for h in heights] + list(FORMATS)
        spinner.text = spinner.values[0]
        self.status('Choose a quality, then tap Download')

    def add(self):
        url = self.root.ids.url.text.strip()
        if not url.startswith('http'):
            return self.status('Enter a valid link')
        self.status('Checking link...')
        quality = self.root.ids.quality.text
        threading.Thread(target=self.fetch, args=(url, quality), daemon=True).start()

    def fetch(self, url, quality):
        try:
            opts = {'quiet': True, 'extract_flat': 'in_playlist', 'noplaylist': True}
            with yt_dlp.YoutubeDL(opts) as ydl:
                data = ydl.extract_info(url, download=False)
            entries = data.get('entries')
            found = list(entries) if entries else [data]
            self.queue(found, url, quality)
        except Exception as e:
            self.set_status(str(e)[:80])

    @mainthread
    def set_status(self, text):
        self.status(text)

    @mainthread
    def queue(self, found, url, quality):
        for n, e in enumerate(found):
            link = e.get('webpage_url') or e.get('url') or url
            key = uuid.uuid4().hex
            self.show(key, {
                'id': e.get('id') or link,
                'url': link, 'title': e.get('title') or link, 'quality': quality,
                'state': 'queued', 'percent': 0, 'info': ''})
            self.colorize(self.items[key]['id'], key, hero=n == 0)
        self.status(f'{len(found)} download(s) added')
        self.root.ids.url.text = ''
        self.save()

    def show(self, key, item):
        row = Row()
        row.key = key
        self.items[key], self.rows[key] = item, row
        if item.get('color'):
            self.colors[item.get('id')] = item['color']
            row.tint = theme.tokens(item['color'])['card']
        self.root.ids.rows.add_widget(row)

    def tick(self, _):
        for key, item in self.items.items():
            if (item['state'] == 'queued' and len(self.active) < MAX_ACTIVE
                    and key not in self.active):
                self.active.add(key)
                self.stops.discard(key)
                item['state'] = 'downloading'
                threading.Thread(target=self.download, args=(key, item), daemon=True).start()
            ids = self.rows[key].ids
            ids.title.text = item['title']
            ids.bar.value = item['percent']
            ids.info.text = f"{item['state']}  {item['info']}"
            code, text = {'downloading': (0xe034, 'Pause'), 'queued': (0xe034, 'Pause'),
                          'done': (0xe89e, 'Open'), 'paused': (0xe037, 'Resume')
                          }.get(item['state'], (0xe5d5, 'Retry'))
            ids.action.text = label(code, text)

    def download(self, key, item):
        def hook(d):
            if key in self.stops:
                raise Stop()
            total = d.get('total_bytes') or d.get('total_bytes_estimate')
            if total:
                item['percent'] = d.get('downloaded_bytes', 0) * 100 / total
            speed = (d.get('speed') or 0) / 1048576
            item['info'] = f"{item['percent']:.0f}%  {speed:.1f} MB/s  ETA {d.get('eta') or '-'}s"

        opts = {
            'format': FORMATS.get(item['quality'], FORMATS['Best video']),
            'outtmpl': os.path.join(self.folder, '%(title).80B [%(id)s] %(format_id)s.%(ext)s'),
            'progress_hooks': [hook], 'continuedl': True, 'noplaylist': True,
            'retries': 10, 'quiet': True, 'noprogress': True,
        }
        def get(fmt):
            with yt_dlp.YoutubeDL(dict(opts, format=fmt)) as ydl:
                info = ydl.extract_info(item['url'])
            return info, info['requested_downloads'][0]['filepath']

        try:
            m = re.match(r'(\d+)p', item['quality'])
            height = int(m.group(1)) if m else None
            if item['quality'] == 'Best video':
                height = 4320
            video = None
            if height and ANDROID:
                from jnius import autoclass
                webm = autoclass('android.os.Build$VERSION').SDK_INT >= 29
                avc = (f'bv[height<={height}][vcodec^=avc1][ext=mp4]', 'ba[ext=m4a]', 'mp4')
                vp9 = (f'bv[height<={height}][vcodec^=vp][ext=webm]', 'ba[ext=webm]', 'webm')
                tries = [(f'bv[height={height}][vcodec^=avc1][ext=mp4]', 'ba[ext=m4a]', 'mp4')]
                if webm:
                    tries.append((f'bv[height={height}][vcodec^=vp][ext=webm]', 'ba[ext=webm]', 'webm'))
                tries += [vp9, avc] if webm and height > 1080 else [avc]
                for fmt, sound, ext in tries:
                    try:
                        info, video = get(fmt)
                        break
                    except yt_dlp.utils.DownloadError as e:
                        if 'Requested format is not available' not in str(e):
                            raise
            if video:
                _, audio = get(sound)
                item['info'] = 'Merging...'
                path = os.path.splitext(video)[0] + f" {info.get('height')}p.{ext}"
                merge(video, audio, path)
                os.remove(video)
                os.remove(audio)
            else:
                fmt = opts['format']
                if height:
                    fmt = f'best[height<={height}][vcodec!=none][acodec!=none]'
                info, path = get(fmt)
            item.update(title=info.get('title', item['title']), path=path,
                        percent=100,
                        info=f"{info.get('height') or ''}p {os.path.basename(path)}" if height else os.path.basename(path))
            if ANDROID:
                from androidstorage4kivy import SharedStorage
                uri = SharedStorage().copy_to_shared(path)
                if uri:
                    item['uri'] = str(uri.toString())
                    os.remove(path)
            item['state'] = 'done'
        except Exception as e:
            if key in self.stops:
                item['state'] = 'paused'
            else:
                item.update(state='error', info=str(e)[:90])
        self.finished(key)
        if ANDROID:
            import jnius
            jnius.detach()

    @mainthread
    def finished(self, key):
        self.active.discard(key)
        self.save()

    def action(self, key):
        item = self.items[key]
        state = item['state']
        if state in ('downloading', 'queued'):
            self.stops.add(key)
            item['state'] = 'paused'
        elif state == 'done':
            self.open_file(item)
        elif key not in self.active:
            item['state'] = 'queued'

    def open_file(self, item):
        if not (ANDROID and item.get('uri')):
            return self.status(item.get('path', ''))
        from jnius import autoclass
        Intent = autoclass('android.content.Intent')
        Uri = autoclass('android.net.Uri')
        intent = Intent(Intent.ACTION_VIEW)
        kind = 'audio/*' if item['quality'].startswith('Audio') else 'video/*'
        intent.setDataAndType(Uri.parse(item['uri']), kind)
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        autoclass('org.kivy.android.PythonActivity').mActivity.startActivity(intent)

    def remove(self, key):
        self.stops.add(key)
        self.root.ids.rows.remove_widget(self.rows.pop(key))
        self.items.pop(key)
        self.save()


if __name__ == '__main__':
    TubeSaver().run()
