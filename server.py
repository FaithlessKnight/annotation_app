"""Local image annotation workspace. Python 3.10+, standard library only."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import io
import json
import math
import mimetypes
import re
import shutil
import socket
import threading
import uuid
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qs, quote, urlsplit
from xml.sax.saxutils import escape

APP = Path(__file__).resolve().parent
SCRIPTS = APP / 'scripts'
SAMPLES = APP / 'samples'
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif'}
SHAPES = {'rectangle': 2, 'polygon': 3, 'point': 1, 'circle': 2, 'line': 2, 'linestrip': 2}


def load_script(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rename_script = load_script('label_rename', '批量更改label名.py')
duplicate_script = load_script('label_duplicates', '重复标签查询.py')
studio_script = load_script('label_studio', 'convert_labelme_to_labelstudio.py')


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)


def safe_path(root, name):
    relative = PurePosixPath(str(name).replace('\\', '/'))
    if relative.is_absolute() or not relative.parts or any(
        p in {'.', '..'} or ':' in p or p.endswith((' ', '.')) for p in relative.parts
    ):
        raise ValueError('文件路径无效')
    target = root.joinpath(*relative.parts).resolve()
    if not target.is_relative_to(root.resolve()):
        raise ValueError('文件路径超出项目范围')
    return target


def validate_document(doc):
    if not isinstance(doc, dict) or not isinstance(doc.get('shapes'), list):
        raise ValueError('需要包含 shapes 数组的 LabelMe JSON')
    for dim in ('imageWidth', 'imageHeight'):
        if isinstance(doc.get(dim), bool) or not isinstance(doc.get(dim), (int, float)) or not math.isfinite(doc[dim]) or doc[dim] <= 0:
            raise ValueError('图片尺寸必须为正数')
    for shape in doc['shapes']:
        if not isinstance(shape, dict) or not isinstance(shape.get('label'), str) or not shape['label'].strip():
            raise ValueError('每个标注都需要非空标签名')
        kind = shape.get('shape_type', 'polygon')
        points = shape.get('points')
        if kind not in SHAPES or not isinstance(points, list) or len(points) < SHAPES[kind]:
            raise ValueError('标注类型或顶点数量无效')
        if kind not in {'polygon', 'linestrip'} and len(points) != SHAPES[kind]:
            raise ValueError('标注顶点数量无效')
        for point in points:
            if not isinstance(point, list) or len(point) != 2 or any(
                isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) for v in point
            ):
                raise ValueError('标注坐标必须为有限数值')


class Workspace:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()

    def folder(self, project, include_deleted=False):
        if not re.fullmatch(r'[a-f0-9]{32}', str(project)):
            raise ValueError('项目编号无效')
        folder = self.root / project
        if folder.resolve().parent != self.root:
            raise ValueError('项目路径超出工作区范围')
        if not (folder / 'project.json').exists():
            raise FileNotFoundError('项目不存在')
        if not include_deleted and read_json(folder / 'project.json').get('deleted_at'):
            raise FileNotFoundError('数据集已删除，可在回收站恢复')
        return folder

    def project(self, project):
        return read_json(self.folder(project) / 'project.json')

    def projects(self):
        return sorted([p for p in self.all_projects() if not p.get('deleted_at')], key=lambda p: p['created'], reverse=True)

    def all_projects(self):
        return [read_json(p) for p in self.root.glob('*/project.json') if p.parent.resolve().parent == self.root]

    def deleted_projects(self):
        return sorted([p for p in self.all_projects() if p.get('deleted_at')], key=lambda p: p['deleted_at'], reverse=True)

    def delete_project(self, project):
        folder = self.folder(project)
        meta = read_json(folder / 'project.json')
        meta['deleted_at'] = datetime.now().isoformat(timespec='seconds')
        self.event(meta, '数据集移入回收站')
        write_json(folder / 'project.json', meta)
        return {'id': project, 'name': meta['name'], 'deleted_at': meta['deleted_at']}

    def restore_project(self, project):
        folder = self.folder(project, include_deleted=True)
        meta = read_json(folder / 'project.json')
        if not meta.pop('deleted_at', None):
            raise ValueError('该数据集不在回收站中')
        self.event(meta, '从回收站恢复数据集')
        write_json(folder / 'project.json', meta)
        return meta

    def purge_project(self, project, confirmed=False):
        if confirmed is not True:
            raise ValueError('请先确认彻底删除；删除后无法恢复')
        folder = self.folder(project, include_deleted=True)
        meta = read_json(folder / 'project.json')
        if not meta.get('deleted_at'):
            raise ValueError('只能彻底删除回收站中的数据集，请先移入回收站')
        # Check the final absolute directory before recursive removal. A dataset
        # must be a real, direct child of the configured workspace, not a link.
        resolved = folder.resolve()
        if resolved != self.root / project or resolved.parent != self.root or folder.is_symlink() or (hasattr(folder, 'is_junction') and folder.is_junction()):
            raise ValueError('项目路径无效，无法彻底删除')
        shutil.rmtree(resolved)
        return {'id': project, 'name': meta['name'], 'purged': True}

    def create(self, name):
        project = {'id': uuid.uuid4().hex, 'name': str(name).strip()[:100] or '未命名数据集',
                   'created': datetime.now().isoformat(timespec='seconds'), 'images': [], 'custom_labels': [], 'warnings': [], 'events': []}
        folder = self.root / project['id']
        (folder / 'uploads').mkdir(parents=True)
        write_json(folder / 'project.json', project)
        return project

    def upload(self, project, name, raw):
        folder = self.folder(project)
        if self.project(project)['images']:
            raise ValueError('项目已完成导入，请新建项目导入新文件')
        target = safe_path(folder / 'uploads', name)
        if target.suffix.lower() not in IMAGE_EXTS | {'.json'}:
            raise ValueError('不支持的文件格式')
        if target.exists():
            raise ValueError('文件路径重复')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)

    def index(self, project, dimensions):
        folder, meta = self.folder(project), self.project(project)
        if meta['images']:
            raise ValueError('项目已经完成导入')
        uploads = folder / 'uploads'
        images = sorted(p for p in uploads.rglob('*') if p.suffix.lower() in IMAGE_EXTS)
        annotations, warnings = {}, []
        for p in (p for p in uploads.rglob('*') if p.suffix.lower() == '.json'):
            try:
                data = read_json(p)
                if not isinstance(data, dict) or not isinstance(data.get('shapes'), list):
                    raise ValueError('不是 LabelMe 标注')
                annotations[p] = data
            except (ValueError, UnicodeError) as e:
                warnings.append(f'{p.relative_to(uploads)}：{e}')
        used = set()
        for image in images:
            relative = image.relative_to(uploads).as_posix()
            size = dimensions.get(relative, {})
            w, h = size.get('width', 0), size.get('height', 0)
            if any(isinstance(v, bool) or not isinstance(v, int) or not 0 < v <= 100000 for v in (w, h)):
                warnings.append(f'{relative}：浏览器无法解码，未导入')
                continue
            # Prefer a same-directory sidecar, then an explicit imagePath, then a unique stem.
            exact = image.with_suffix('.json')
            candidates = [p for p in annotations if p == exact]
            same_stem = [i for i in images if i.parent == image.parent and i.stem.casefold() == image.stem.casefold()]
            ambiguous_sidecar = len(same_stem) > 1 and bool(candidates)
            if ambiguous_sidecar:
                candidates = []
            if not candidates:
                for p, d in annotations.items():
                    ref = str(d.get('imagePath', '')).replace('\\', '/')
                    if ref and (p.parent / ref).resolve() == image.resolve():
                        candidates.append(p)
            if not candidates:
                candidates = [p for p in annotations if p.stem.casefold() == image.stem.casefold()]
                # The same stem in two image folders is ambiguous without a path match.
                if sum(i.stem.casefold() == image.stem.casefold() for i in images) > 1:
                    candidates = []
            doc = {'version': '5.5.0', 'flags': {}, 'shapes': [], 'imageData': None,
                   'imagePath': image.name, 'imageWidth': w, 'imageHeight': h}
            issue = ''
            if ambiguous_sidecar:
                candidates = []
                issue = '同目录存在同名不同扩展名图片，JSON 未自动配对'
            if len(candidates) == 1 and candidates[0] not in used:
                try:
                    original = annotations[candidates[0]]
                    doc.update(original)
                    doc['imageWidth'], doc['imageHeight'] = w, h
                    validate_document(doc)
                    old_size = original.get('imageWidth'), original.get('imageHeight')
                    if old_size != (w, h):
                        issue = 'JSON 尺寸与图片不一致，需核对坐标'
                    used.add(candidates[0])
                except ValueError as e:
                    issue = f'原始标注未载入：{e}'
                    doc = {'version': '5.5.0', 'flags': {}, 'shapes': [], 'imageData': None,
                           'imagePath': image.name, 'imageWidth': w, 'imageHeight': h}
            elif len(candidates) > 1:
                issue = '匹配到多个 JSON，未自动载入'
            doc['imagePath'], doc['imageData'] = image.name, None
            record = {'id': uuid.uuid4().hex, 'path': relative, 'name': image.name,
                      'width': w, 'height': h, 'status': 'pending', 'revision': 0, 'issue': issue}
            self.summarize(record, doc)
            meta['images'].append(record)
            write_json(folder / 'annotations' / (record['id'] + '.json'), doc)
        warnings += [f'{p.relative_to(uploads)}：未匹配到唯一图片，原文件已保留' for p in annotations if p not in used]
        meta['warnings'] = warnings
        self.event(meta, f'导入 {len(meta["images"])} 张图片')
        write_json(folder / 'project.json', meta)
        return meta

    @staticmethod
    def summarize(record, doc):
        record['count'] = len(doc['shapes'])
        record['labels'] = dict(Counter(s['label'] for s in doc['shapes']))
        if record['status'] != 'reviewed':
            record['status'] = 'annotated' if doc['shapes'] else 'pending'

    @staticmethod
    def event(meta, message):
        meta['events'] = ([{'time': datetime.now().isoformat(timespec='seconds'), 'message': message}] + meta['events'])[:100]

    def record(self, project, image):
        meta = self.project(project)
        record = next((r for r in meta['images'] if r['id'] == image), None)
        if record is None:
            raise FileNotFoundError('图片不存在')
        return meta, record

    def annotation(self, project, image):
        _, record = self.record(project, image)
        return {'record': record, 'document': read_json(self.folder(project) / 'annotations' / (image + '.json'))}

    def save(self, project, image, document, revision, reviewed=False):
        meta, record = self.record(project, image)
        if record['revision'] != revision:
            raise ValueError('标注已在其他页面更新，请刷新后重试')
        validate_document(document)
        if (document['imageWidth'], document['imageHeight']) != (record['width'], record['height']):
            raise ValueError('不能改变原始图片尺寸')
        folder = self.folder(project)
        target = folder / 'annotations' / (image + '.json')
        backup = folder / 'backups' / (datetime.now().strftime('%Y%m%d_%H%M%S_%f')) / target.name
        backup.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, backup)
        document['imagePath'], document['imageData'] = record['name'], None
        write_json(target, document)
        record['revision'] += 1
        record['status'] = 'reviewed' if reviewed else 'pending'
        if reviewed:
            record['issue'] = ''
        self.summarize(record, document)
        self.event(meta, f'{"完成复核" if reviewed else "保存标注"} · {record["name"]}')
        write_json(folder / 'project.json', meta)
        return meta

    def rename(self, project, old, new, preview=False):
        if not old.strip() or not new.strip() or old == new or len(new) > 100:
            raise ValueError('请输入不同的有效标签名（最多 100 字）')
        meta, folder = self.project(project), self.folder(project)
        affected = [r for r in meta['images'] if old in r['labels']]
        result = {'files': len(affected), 'shapes': sum(r['labels'][old] for r in affected)}
        if preview or not affected:
            return result
        backup = folder / 'backups' / ('rename_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
        backup.mkdir(parents=True)
        for r in affected:
            path = folder / 'annotations' / (r['id'] + '.json')
            shutil.copy2(path, backup / path.name)
            # Reuse the library's file-level label rename implementation on working copies.
            report = rename_script.rename_labels_in_file(path, old, new)
            if report['error']:
                raise ValueError(report['error'])
            r['revision'] += 1
            r['status'] = 'pending'
            self.summarize(r, read_json(path))
        self.event(meta, f'批量改名 {old} → {new} · {result["files"]} 个文件 / {result["shapes"]} 个标注')
        meta['custom_labels'] = sorted(set(new if label == old else label for label in meta.get('custom_labels', [])))
        write_json(folder / 'project.json', meta)
        return {**result, 'project': meta}

    def add_label(self, project, label):
        label = str(label).strip()
        if not label or len(label) > 100:
            raise ValueError('标签名称需要 1 至 100 个字符')
        meta = self.project(project)
        meta['custom_labels'] = sorted(set(meta.get('custom_labels', []) + [label]))
        write_json(self.folder(project) / 'project.json', meta)
        return meta

    def quality(self, project):
        meta, folder = self.project(project), self.folder(project)
        issues, hashes = [], defaultdict(list)
        for r in meta['images']:
            path = folder / 'annotations' / (r['id'] + '.json')
            doc = read_json(path)
            if r['issue']:
                issues.append({'id': r['id'], 'name': r['name'], 'level': 'error', 'message': r['issue']})
            if not doc['shapes'] and r['status'] != 'reviewed':
                issues.append({'id': r['id'], 'name': r['name'], 'level': 'warning', 'message': '尚无标注；负样本可直接完成复核'})
            _, repeated, _ = duplicate_script.find_duplicate_labels(path)
            if repeated:
                issues.append({'id': r['id'], 'name': r['name'], 'level': 'info',
                               'message': '同名多实例（请按业务核实）：' + '、'.join(f'{k} × {v}' for k, v in repeated.items())})
            for i, shape in enumerate(doc['shapes']):
                points = shape['points']
                if any(x < 0 or y < 0 or x > r['width'] or y > r['height'] for x, y in points):
                    issues.append({'id': r['id'], 'name': r['name'], 'level': 'error', 'message': f'第 {i+1} 个标注超出图片边界'})
                area = 1
                if shape.get('shape_type') == 'rectangle':
                    area = abs((points[1][0]-points[0][0]) * (points[1][1]-points[0][1]))
                elif shape.get('shape_type', 'polygon') == 'polygon':
                    area = abs(sum(points[j][0]*points[(j+1)%len(points)][1] - points[(j+1)%len(points)][0]*points[j][1] for j in range(len(points)))) / 2
                if area < 1:
                    issues.append({'id': r['id'], 'name': r['name'], 'level': 'error', 'message': f'第 {i+1} 个标注面积过小'})
            with safe_path(folder / 'uploads', r['path']).open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest() if hasattr(hashlib, 'file_digest') else hashlib.sha256(stream.read()).hexdigest()
            hashes[digest].append(r)
        groups = [[{'id': r['id'], 'name': r['name']} for r in group] for group in hashes.values() if len(group) > 1]
        for group in groups:
            for r in group:
                issues.append({**r, 'level': 'warning', 'message': f'文件内容完全重复 · 共 {len(group)} 张'})
        return {'issues': issues, 'duplicates': groups, 'warnings': meta['warnings']}

    def export(self, project, fmt, label=''):
        if fmt not in {'labelme', 'yolo', 'studio'}:
            raise ValueError('不支持的导出格式')
        meta, folder = self.project(project), self.folder(project)
        records = [r for r in meta['images'] if not label or label in r['labels']]
        if not records:
            raise ValueError('没有符合条件的图片')
        classes = sorted({k for r in records for k in r['labels']})
        memory, tasks, skipped, paths = io.BytesIO(), [], [], set()
        converter = studio_script.LabelMeToLabelStudioConverter()
        with zipfile.ZipFile(memory, 'w', zipfile.ZIP_DEFLATED) as z:
            for r in records:
                doc = read_json(folder / 'annotations' / (r['id'] + '.json'))
                doc['imageData'] = None
                relative = PurePosixPath(r['path'])
                # Separate image folders avoid collisions between same-stem jpg/png files.
                base = PurePosixPath('dataset') / r['id'] / relative.name
                ann_path = base.with_suffix('.json').as_posix()
                if ann_path in paths:
                    raise ValueError('输出文件冲突')
                paths.add(ann_path)
                z.write(safe_path(folder / 'uploads', r['path']), base.as_posix())
                doc['imagePath'] = base.name
                if fmt == 'labelme':
                    z.writestr(ann_path, json.dumps(doc, ensure_ascii=False, indent=2))
                elif fmt == 'yolo':
                    lines = []
                    for i, s in enumerate(doc['shapes']):
                        if s.get('shape_type') != 'rectangle':
                            skipped.append(f'{r["path"]} / 标注 {i+1}：仅 YOLO 检测框支持 rectangle')
                            continue
                        (x1, y1), (x2, y2) = s['points']
                        if not (0 <= min(x1,x2) < max(x1,x2) <= r['width'] and 0 <= min(y1,y2) < max(y1,y2) <= r['height']):
                            skipped.append(f'{r["path"]} / 标注 {i+1}：矩形越界或面积为零')
                            continue
                        lines.append(f'{classes.index(s["label"])} {(x1+x2)/2/r["width"]:.8f} {(y1+y2)/2/r["height"]:.8f} {abs(x2-x1)/r["width"]:.8f} {abs(y2-y1)/r["height"]:.8f}')
                    z.writestr(base.with_suffix('.txt').as_posix(), '\n'.join(lines))
                else:
                    results = []
                    for i, s in enumerate(doc['shapes']):
                        if s.get('shape_type', 'polygon') not in {'rectangle', 'polygon', 'point'}:
                            skipped.append(f'{r["path"]} / 标注 {i+1}：Label Studio 首版仅转换矩形、多边形、关键点')
                            continue
                        converted = converter._convert_shape({**s, 'shape_type': s.get('shape_type', 'polygon')}, r['width'], r['height'])
                        converted['from_name'] = {'rectangle': 'rect', 'polygon': 'poly', 'point': 'point'}[s.get('shape_type', 'polygon')]
                        results.append(converted)
                    tasks.append({'data': {'image': '/data/local-files/?d=' + quote(base.as_posix())}, 'annotations': [{'result': results}]})
            report = {'format': fmt, 'images': len(records), 'classes': classes, 'skipped': skipped,
                      'source_project': meta['name'], 'image_mapping': {r['id']: r['path'] for r in records}}
            z.writestr('export_report.json', json.dumps(report, ensure_ascii=False, indent=2))
            if fmt == 'yolo':
                z.writestr('classes.txt', '\n'.join(classes))
                z.writestr('README.txt', 'YOLO detection only. Each image and same-stem TXT share a dataset/<id>/ folder.\nSee classes.txt for class ids and export_report.json for skipped annotations.\nSplit and arrange images/labels before training; this is not a training configuration.\n')
            if fmt == 'studio':
                z.writestr('tasks.json', json.dumps(tasks, ensure_ascii=False, indent=2))
                labels_xml = ''.join(f'<Label value="{escape(c, {chr(34): "&quot;"})}"/>' for c in classes)
                z.writestr('label_config.xml', '<View><Image name="image" value="$image"/><RectangleLabels name="rect" toName="image">' + labels_xml + '</RectangleLabels><PolygonLabels name="poly" toName="image">' + labels_xml + '</PolygonLabels><KeyPointLabels name="point" toName="image">' + labels_xml + '</KeyPointLabels></View>')
                z.writestr('README.txt', 'Extract this archive into your Label Studio local-files document root.\nEnable local file serving and set LABEL_STUDIO_LOCAL_FILES_DOCUMENT_ROOT to that root.\nUse label_config.xml as the labeling configuration, then import tasks.json.\nSee export_report.json for skipped annotations.\n')
        self.event(meta, f'导出 {fmt.upper()} · {len(records)} 张图片')
        write_json(folder / 'project.json', meta)
        return memory.getvalue()


class LocalHTTPServer(ThreadingHTTPServer):
    # Python's HTTPServer enables address reuse; on Windows it can let two
    # servers accept requests on the same port after an application is moved.
    allow_reuse_address = False
    allow_reuse_port = False

    def server_bind(self):
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class Handler(BaseHTTPRequestHandler):
    server_version = 'Annota/1.0'

    def send(self, data, mime='application/json; charset=utf-8', status=200, download=''):
        if not isinstance(data, bytes):
            data = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Cache-Control', 'no-store')
        if download:
            self.send_header('Content-Disposition', f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.headers.get('Host') not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'}:
            return self.send({'error': '请使用本机地址访问'}, status=403)
        try:
            with self.server.workspace.lock:
                self.route('GET')
        except (ValueError, KeyError, TypeError) as e:
            self.send({'error': str(e)}, status=400)
        except FileNotFoundError as e:
            self.send({'error': str(e)}, status=404)
        except Exception as e:
            self.log_error('%s', e)
            self.send({'error': '读取失败，请查看服务端日志'}, status=500)

    def do_POST(self):
        # Same-origin requests only; no CORS or arbitrary local filesystem access.
        origin, host = self.headers.get('Origin'), self.headers.get('Host', '')
        if host not in {f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}'} or (origin and origin != 'http://' + host) or self.headers.get('Sec-Fetch-Site') == 'cross-site':
            return self.send({'error': '不允许跨站请求'}, status=403)
        try:
            with self.server.workspace.lock:
                self.route('POST')
        except (ValueError, KeyError, TypeError, UnicodeError) as e:
            self.send({'error': str(e)}, status=400)
        except FileNotFoundError as e:
            self.send({'error': str(e)}, status=404)
        except Exception as e:
            self.log_error('%s', e)
            self.send({'error': '操作失败，请查看服务端日志'}, status=500)

    def route(self, method):
        url = urlsplit(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        ws = self.server.workspace
        if method == 'GET':
            if url.path == '/api/samples':
                sample_dir = SAMPLES
                return self.send([{'name': p.name, 'url': '/api/sample?name=' + quote(p.name)} for p in sorted(sample_dir.glob('*.jpg'))])
            if url.path == '/api/sample':
                path = safe_path(SAMPLES, query['name'])
                if path.suffix.lower() != '.jpg':
                    raise ValueError('无效示例图片')
                return self.send(path.read_bytes(), 'image/jpeg')
            if url.path == '/api/projects':
                return self.send(ws.projects())
            if url.path == '/api/trash':
                return self.send(ws.deleted_projects())
            if url.path == '/api/project':
                return self.send(ws.project(query['project']))
            if url.path == '/api/annotation':
                return self.send(ws.annotation(query['project'], query['image']))
            if url.path == '/api/image':
                _, record = ws.record(query['project'], query['image'])
                path = safe_path(ws.folder(query['project']) / 'uploads', record['path'])
                return self.send(path.read_bytes(), mimetypes.guess_type(path)[0] or 'application/octet-stream')
            if url.path == '/api/quality':
                return self.send(ws.quality(query['project']))
            if url.path == '/api/export':
                data = ws.export(query['project'], query.get('format', 'labelme'), query.get('label', ''))
                return self.send(data, 'application/zip', download='annota-' + query.get('format', 'labelme') + '.zip')
            path = APP / 'web' / ('index.html' if url.path == '/' else url.path.lstrip('/'))
            path = safe_path(APP / 'web', path.relative_to(APP / 'web').as_posix())
            return self.send(path.read_bytes(), (mimetypes.guess_type(path)[0] or 'text/plain') + '; charset=utf-8')
        size = int(self.headers.get('Content-Length', 0))
        if not 0 < size <= 100 * 1024 * 1024:
            raise ValueError('单次上传需为 1 字节至 100 MB')
        raw = self.rfile.read(size)
        if url.path == '/api/upload':
            ws.upload(query['project'], query['path'], raw)
            return self.send({'ok': True})
        body = json.loads(raw)
        if url.path == '/api/projects':
            return self.send(ws.create(body.get('name', '')))
        if url.path == '/api/projects/delete':
            return self.send(ws.delete_project(body['project']))
        if url.path == '/api/projects/restore':
            return self.send(ws.restore_project(body['project']))
        if url.path == '/api/projects/purge':
            return self.send(ws.purge_project(body['project'], body.get('confirmed', False)))
        if url.path == '/api/index':
            return self.send(ws.index(body['project'], body['dimensions']))
        if url.path == '/api/save':
            return self.send(ws.save(body['project'], body['image'], body['document'], body['revision'], body.get('reviewed', False)))
        if url.path == '/api/rename':
            return self.send(ws.rename(body['project'], body['old'], body['new'], body.get('preview', False)))
        if url.path == '/api/labels':
            return self.send(ws.add_label(body['project'], body['label']))
        raise FileNotFoundError('接口不存在')


def main():
    parser = argparse.ArgumentParser(description='Annota 本地图像标注工作台')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--data', type=Path, default=APP / 'data')
    args = parser.parse_args()
    server = LocalHTTPServer(('127.0.0.1', args.port), Handler)
    server.workspace = Workspace(args.data)
    print(f'Annota ready: http://127.0.0.1:{args.port}', flush=True)
    print(f'Working copies: {args.data.resolve()}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
