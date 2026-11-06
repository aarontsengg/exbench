import io
import tarfile
import unittest
from agent_runner import make_patch, unpack_snapshot, changed_paths


class RunnerTests(unittest.TestCase):
    def test_patch_includes_add_modify_delete_and_mode(self):
        before = {'lib/a.ex': (False, b'old\n'), 'lib/b.ex': (False, b'delete\n'), 'test/a.exs': (False, b'protected')}
        after = {'lib/a.ex': (True, b'new\n'), 'lib/new.ex': (False, b'new file\n'), 'test/a.exs': (False, b'changed')}
        patch = make_patch(before, after).decode()
        self.assertIn('deleted file mode', patch)
        self.assertIn('new file mode', patch)
        self.assertIn('new mode 100755', patch)
        self.assertNotIn('test/a.exs', patch)
        self.assertIn('test/a.exs', changed_paths(before, after))

    def test_empty_patch(self):
        files = {'lib/a.ex': (False, b'same\n')}
        self.assertEqual(make_patch(files, files), b'')

    def test_unsafe_archive_rejected(self):
        for name, kind in [('../escape', tarfile.REGTYPE), ('/escape', tarfile.REGTYPE), ('lib/link', tarfile.SYMTYPE)]:
            stream = io.BytesIO()
            with tarfile.open(fileobj=stream, mode='w') as archive:
                item = tarfile.TarInfo(name)
                item.type = kind
                archive.addfile(item)
            with self.assertRaises(ValueError):
                unpack_snapshot(stream.getvalue())

    def test_checkout_archive_normalization(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode='w') as archive:
            for name, data, mode in [('./lib/a.ex', b'a\n', 0o644), ('./lib/run.sh', b'#!/bin/sh\n', 0o755),
                                     ('./deps/x/y.ex', b'ignored', 0o644), ('./_build/z', b'ignored', 0o644),
                                     ('./.git/config', b'ignored', 0o644)]:
                item = tarfile.TarInfo(name)
                item.size = len(data)
                item.mode = mode
                archive.addfile(item, io.BytesIO(data))
        files = unpack_snapshot(stream.getvalue(), checkout_archive=True)
        self.assertEqual(sorted(files), ['lib/a.ex', 'lib/run.sh'])
        self.assertEqual(files['lib/run.sh'], (True, b'#!/bin/sh\n'))
        self.assertEqual(files['lib/a.ex'][0], False)

    def test_nested_git_metadata_rejected(self):
        stream = io.BytesIO()
        with tarfile.open(fileobj=stream, mode='w') as archive:
            item = tarfile.TarInfo('lib/vendor/.git/config')
            item.size = 1
            archive.addfile(item, io.BytesIO(b'x'))
        with self.assertRaises(ValueError):
            unpack_snapshot(stream.getvalue(), checkout_archive=True)


if __name__ == '__main__':
    unittest.main()
