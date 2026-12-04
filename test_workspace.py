"""Integration tests for working-copy integrity and annotation interoperability."""
import io
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from server import Handler, LocalHTTPServer, Workspace, safe_path


def document(shapes=None):
    return {'version': '5.0', 'flags': {'custom': True}, 'custom_metadata': '保留自定义信息',
            'imageWidth': 100, 'imageHeight': 80, 'imagePath': '../images/中文.jpg',
            'imageData': None, 'shapes': shapes or []}


def rectangle(label='手掌'):
    return {'label': label, 'shape_type': 'rectangle', 'points': [[10, 20], [50, 60]], 'flags': {}, 'group_id': 7}


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.ws = Workspace(self.temp.name)
        self.p = self.ws.create('中文测试')

    def tearDown(self):
        self.temp.cleanup()

    def imported(self, shapes=None):
        self.ws.upload(self.p['id'], 'images/中文.jpg', b'image-test-data')
        self.original = json.dumps(document(shapes), ensure_ascii=False).encode('utf-8')
        self.ws.upload(self.p['id'], 'json/中文.json', self.original)
        return self.ws.index(self.p['id'], {'images/中文.jpg': {'width': 100, 'height': 80}})

    def test_copy_save_revision_and_backup(self):
        p = self.imported([rectangle()])
        image = p['images'][0]['id']
        doc = self.ws.annotation(p['id'], image)['document']
        self.assertEqual(doc['shapes'][0]['group_id'], 7)
        doc['shapes'][0]['points'][1] = [70, 70]
        saved = self.ws.save(p['id'], image, doc, 0, True)
        self.assertEqual(saved['images'][0]['status'], 'reviewed')
        self.assertEqual(self.ws.annotation(p['id'], image)['document']['custom_metadata'], '保留自定义信息')
        original = self.ws.folder(p['id']) / 'uploads/json/中文.json'
        self.assertEqual(original.read_bytes(), self.original)
        backup = list((self.ws.folder(p['id']) / 'backups').rglob('*.json'))
        self.assertEqual(json.loads(backup[0].read_text(encoding='utf-8'))['shapes'][0]['points'][1], [50, 60])
        with self.assertRaisesRegex(ValueError, '其他页面'):
            self.ws.save(p['id'], image, doc, 0)
        reopened = Workspace(self.temp.name).annotation(p['id'], image)
        self.assertEqual(reopened['record']['revision'], 1)
        self.ws.add_label(p['id'], '尚未使用的类别')
        self.assertIn('尚未使用的类别', Workspace(self.temp.name).project(p['id'])['custom_labels'])

    def test_library_rename_preview_merge_and_review_reset(self):
        p = self.imported([rectangle('旧名'), rectangle('手掌')])
        image = p['images'][0]['id']
        self.ws.save(p['id'], image, self.ws.annotation(p['id'], image)['document'], 0, True)
        self.assertEqual(self.ws.rename(p['id'], '旧名', '手掌', True), {'files': 1, 'shapes': 1})
        self.assertEqual(self.ws.annotation(p['id'], image)['document']['shapes'][0]['label'], '旧名')
        result = self.ws.rename(p['id'], '旧名', '手掌')
        self.assertEqual(result['project']['images'][0]['labels'], {'手掌': 2})
        self.assertEqual(result['project']['images'][0]['status'], 'annotated')
        self.assertEqual(result['project']['images'][0]['revision'], 2)

    def test_exports_preserve_data_and_report_unsupported_shapes(self):
        p = self.imported([rectangle(), {'label': '指尖', 'shape_type': 'point', 'points': [[20, 30]], 'flags': {}}])
        for fmt in ('labelme', 'yolo', 'studio'):
            with zipfile.ZipFile(io.BytesIO(self.ws.export(p['id'], fmt))) as z:
                report = json.loads(z.read('export_report.json'))
                self.assertEqual(report['images'], 1)
                if fmt == 'labelme':
                    path = next(n for n in z.namelist() if n.startswith('dataset/') and n.endswith('.json'))
                    data = json.loads(z.read(path))
                    self.assertEqual(data['flags'], {'custom': True})
                    self.assertEqual(data['shapes'][0]['group_id'], 7)
                    self.assertIn(str(Path(path).parent / data['imagePath']).replace('\\', '/'), z.namelist())
                elif fmt == 'yolo':
                    txt = next(n for n in z.namelist() if n.startswith('dataset/') and n.endswith('.txt'))
                    values = z.read(txt).decode().split()
                    self.assertEqual(list(map(float, values[1:])), [.3, .5, .4, .5])
                    classes = z.read('classes.txt').decode().splitlines()
                    self.assertEqual(classes[int(values[0])], '手掌')
                    self.assertEqual(len(report['skipped']), 1)
                else:
                    results = json.loads(z.read('tasks.json'))[0]['annotations'][0]['result']
                    self.assertEqual([r['type'] for r in results], ['rectanglelabels', 'keypointlabels'])
                    self.assertEqual(results[0]['value']['width'], 40)
                    self.assertNotIn(b'2374807488', z.read('tasks.json'))
                    self.assertIn(b'name="rect"', z.read('label_config.xml'))

    def test_quality_distinguishes_multiple_instances_from_errors(self):
        shape = rectangle()
        p = self.imported([shape, rectangle(), {'label': '越界', 'shape_type': 'point', 'points': [[101, 80]]}])
        issues = self.ws.quality(p['id'])['issues']
        self.assertEqual(sum(i['level'] == 'info' for i in issues), 1)
        self.assertEqual(sum(i['level'] == 'error' for i in issues), 1)
        doc = self.ws.annotation(p['id'], p['images'][0]['id'])['document']
        doc['shapes'][0]['points'][0][0] = float('nan')
        with self.assertRaisesRegex(ValueError, '有限数值'):
            self.ws.save(p['id'], p['images'][0]['id'], doc, 0)

    def test_ambiguous_pairing_malformed_json_and_path_containment(self):
        for path in ('../escape.jpg', 'C:/escape.jpg', '/absolute.jpg', 'a/../../escape.jpg'):
            with self.assertRaises(ValueError):
                self.ws.upload(self.p['id'], path, b'bad')
        self.ws.upload(self.p['id'], 'a/same.jpg', b'a')
        self.ws.upload(self.p['id'], 'b/same.jpg', b'b')
        self.ws.upload(self.p['id'], 'json/same.json', json.dumps(document([rectangle()])).encode())
        self.ws.upload(self.p['id'], 'broken.json', b'{broken')
        p = self.ws.index(self.p['id'], {f'{x}/same.jpg': {'width': 100, 'height': 80} for x in ('a', 'b')})
        self.assertEqual([r['count'] for r in p['images']], [0, 0])
        self.assertEqual(len(p['warnings']), 2)
        with zipfile.ZipFile(io.BytesIO(self.ws.export(p['id'], 'labelme'))) as z:
            self.assertEqual(len([n for n in z.namelist() if n.endswith('.jpg')]), 2)

    def test_empty_review_duplicates_and_filtered_export(self):
        self.ws.upload(self.p['id'], 'first.jpg', b'identical')
        self.ws.upload(self.p['id'], 'second.jpg', b'identical')
        p = self.ws.index(self.p['id'], {name: {'width': 100, 'height': 80} for name in ('first.jpg', 'second.jpg')})
        self.assertEqual(len(self.ws.quality(p['id'])['duplicates']), 1)
        r = p['images'][0]
        self.ws.save(p['id'], r['id'], self.ws.annotation(p['id'], r['id'])['document'], 0, True)
        issues = self.ws.quality(p['id'])['issues']
        self.assertFalse(any(i['id'] == r['id'] and '尚无标注' in i['message'] for i in issues))
        other = p['images'][1]
        doc = self.ws.annotation(p['id'], other['id'])['document']
        doc['shapes'] = [rectangle('选择我')]
        self.ws.save(p['id'], other['id'], doc, 0)
        with zipfile.ZipFile(io.BytesIO(self.ws.export(p['id'], 'labelme', '选择我'))) as z:
            self.assertEqual(json.loads(z.read('export_report.json'))['images'], 1)

    def test_delete_and_restore_preserve_images_annotations_and_backups(self):
        p = self.imported([rectangle()])
        other = self.ws.create('保留的数据集')
        image = p['images'][0]['id']
        doc = self.ws.annotation(p['id'], image)['document']
        self.ws.save(p['id'], image, doc, 0, True)
        folder = self.ws.folder(p['id'])
        original_files = {f.relative_to(folder): f.read_bytes() for f in folder.rglob('*') if f.is_file() and f.name != 'project.json'}
        result = self.ws.delete_project(p['id'])
        self.assertEqual(result['id'], p['id'])
        self.assertEqual([r['id'] for r in self.ws.projects()], [other['id']])
        self.assertEqual(self.ws.deleted_projects()[0]['id'], p['id'])
        reopened = Workspace(self.temp.name)
        with self.assertRaises(FileNotFoundError):
            reopened.project(p['id'])
        with self.assertRaises(FileNotFoundError):
            reopened.save(p['id'], image, doc, 1)
        restored = reopened.restore_project(p['id'])
        self.assertNotIn('deleted_at', restored)
        self.assertEqual(restored['images'][0]['status'], 'reviewed')
        self.assertEqual(restored['images'][0]['revision'], 1)
        self.assertEqual(reopened.deleted_projects(), [])
        self.assertEqual(len(reopened.projects()), 2)
        self.assertEqual(original_files, {f.relative_to(folder): f.read_bytes() for f in folder.rglob('*') if f.is_file() and f.name != 'project.json'})

    def test_delete_last_empty_project_and_reject_invalid_operations(self):
        for invalid in ('../outside', '/absolute', 'g'*32, ''):
            with self.assertRaises(ValueError):
                self.ws.delete_project(invalid)
            with self.assertRaises(ValueError):
                self.ws.restore_project(invalid)
        with self.assertRaises(ValueError):
            self.ws.restore_project(self.p['id'])
        with self.assertRaises(FileNotFoundError):
            self.ws.delete_project('f'*32)
        self.ws.delete_project(self.p['id'])
        self.assertEqual(self.ws.projects(), [])
        with self.assertRaises(FileNotFoundError):
            self.ws.delete_project(self.p['id'])
        self.assertEqual(self.ws.restore_project(self.p['id'])['images'], [])

    def test_purge_removes_only_confirmed_trashed_project_files(self):
        source = Path(self.temp.name) / 'original-source.jpg'
        source.write_bytes(b'keep the original source image')
        p = self.imported([rectangle()])
        image = p['images'][0]['id']
        self.ws.save(p['id'], image, self.ws.annotation(p['id'], image)['document'], 0, True)
        folder = self.ws.folder(p['id']).resolve()
        other = self.ws.create('不能删除的其他项目')
        other_meta = (self.ws.folder(other['id']) / 'project.json').read_bytes()
        self.assertTrue(any((folder / 'backups').rglob('*.json')))
        self.ws.delete_project(p['id'])
        result = self.ws.purge_project(p['id'], True)
        self.assertEqual(result, {'id': p['id'], 'name': p['name'], 'purged': True})
        self.assertFalse(folder.exists())
        self.assertEqual(self.ws.deleted_projects(), [])
        self.assertEqual(source.read_bytes(), b'keep the original source image')
        self.assertEqual((self.ws.folder(other['id']) / 'project.json').read_bytes(), other_meta)
        with self.assertRaises(FileNotFoundError):
            self.ws.restore_project(p['id'])
        with self.assertRaises(FileNotFoundError):
            self.ws.purge_project(p['id'], True)

    def test_purge_requires_trash_confirmation_and_valid_project_id(self):
        with self.assertRaisesRegex(ValueError, '只能彻底删除回收站'):
            self.ws.purge_project(self.p['id'], True)
        self.ws.delete_project(self.p['id'])
        for unconfirmed in (False, None, 1, 'true'):
            with self.assertRaisesRegex(ValueError, '请先确认'):
                self.ws.purge_project(self.p['id'], unconfirmed)
        for invalid in ('../outside', '/absolute', '', 'f'*33):
            with self.assertRaises(ValueError):
                self.ws.purge_project(invalid, True)
        self.assertTrue((self.ws.root / self.p['id']).exists())
        self.assertEqual(self.ws.restore_project(self.p['id'])['id'], self.p['id'])

    def test_http_import_save_export_and_cross_site_rejection(self):
        httpd = LocalHTTPServer(('127.0.0.1', 0), Handler)
        httpd.workspace = self.ws
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{httpd.server_port}'
        def request(path, body=None, origin=None):
            headers = {'Content-Type': 'application/json'}
            if origin:
                headers['Origin'] = origin
            req = urllib.request.Request(base+path, None if body is None else json.dumps(body).encode(), headers)
            return urllib.request.urlopen(req)
        try:
            self.assertEqual(request('/').status, 200)
            with self.assertRaises(OSError):
                LocalHTTPServer(('127.0.0.1', httpd.server_port), Handler)
            created = json.load(request('/api/projects', {'name': 'HTTP 项目'}))
            image_request = urllib.request.Request(base+f'/api/upload?project={created["id"]}&path=test.jpg', b'image', {'Content-Type': 'application/octet-stream'})
            self.assertEqual(urllib.request.urlopen(image_request).status, 200)
            p = json.load(request('/api/index', {'project': created['id'], 'dimensions': {'test.jpg': {'width': 100, 'height': 80}}}))
            ann = json.load(request(f'/api/annotation?project={p["id"]}&image={p["images"][0]["id"]}'))
            ann['document']['shapes'] = [rectangle()]
            saved = json.load(request('/api/save', {'project': p['id'], 'image': p['images'][0]['id'], 'document': ann['document'], 'revision': 0}))
            self.assertEqual(saved['images'][0]['count'], 1)
            self.assertTrue(request(f'/api/export?project={p["id"]}&format=labelme').read().startswith(b'PK'))
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                request('/api/projects', {'name': '恶意来源'}, 'https://other.example')
            self.assertEqual(ctx.exception.code, 403)
            ctx.exception.close()
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                request('/api/projects/delete', {'project': p['id']}, 'https://other.example')
            self.assertEqual(ctx.exception.code, 403)
            ctx.exception.close()
            self.assertEqual(json.load(request('/api/projects/delete', {'project': p['id']}))['id'], p['id'])
            self.assertFalse(any(row['id'] == p['id'] for row in json.load(request('/api/projects'))))
            self.assertEqual(json.load(request('/api/trash'))[0]['id'], p['id'])
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                request(f'/api/project?project={p["id"]}')
            self.assertEqual(ctx.exception.code, 404)
            ctx.exception.close()
            restored = json.load(request('/api/projects/restore', {'project': p['id']}))
            self.assertEqual(restored['images'][0]['count'], 1)
            self.assertEqual(json.load(request('/api/trash')), [])
            request('/api/projects/delete', {'project': p['id']}).close()
            for body, origin, expected in (({'project': p['id'], 'confirmed': True}, 'https://other.example', 403), ({'project': p['id']}, None, 400)):
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    request('/api/projects/purge', body, origin)
                self.assertEqual(ctx.exception.code, expected)
                ctx.exception.close()
            purged = json.load(request('/api/projects/purge', {'project': p['id'], 'confirmed': True}))
            self.assertTrue(purged['purged'])
            self.assertEqual(json.load(request('/api/trash')), [])
            self.assertFalse((self.ws.root / p['id']).exists())
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join()


if __name__ == '__main__':
    unittest.main()
