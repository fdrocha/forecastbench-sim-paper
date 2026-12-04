"""Synthetic checks of the data folder's SHA256SUMS.txt."""
from fbsim_paper import datacheck


def test_write_then_check_reports_missing_changed_added(tmp_path):
    (tmp_path/'datasets/a').mkdir(parents=True)
    (tmp_path/'datasets/a/x.csv').write_text('1')
    (tmp_path/'datasets/a/y.csv').write_text('2')
    (tmp_path/'.DS_Store').write_text('')
    assert datacheck.write(tmp_path) == 2
    assert datacheck.check(tmp_path) == dict(files=2, missing=[], changed=[], added=[])
    (tmp_path/'datasets/a/x.csv').write_text('changed')
    (tmp_path/'datasets/a/y.csv').unlink()
    (tmp_path/'datasets/z.json').write_text('{}')
    assert datacheck.check(tmp_path) == dict(files=2, missing=['datasets/a/y.csv'], changed=['datasets/a/x.csv'],
                                             added=['datasets/z.json'])


def test_installed_scorers_match_pin():
    assert datacheck.pin() == []


def test_package_zips_the_listed_files_reproducibly_and_refuses_a_mismatch(tmp_path):
    import zipfile, pytest
    data = tmp_path/'data'; (data/'datasets/a').mkdir(parents=True)
    (data/'datasets/a/x.csv').write_text('1'); (data/'README.md').write_text('r'); (data/'.DS_Store').write_text('')
    datacheck.write(data)
    first = datacheck.package(data, tmp_path/'one.zip')
    assert first['files'] == 3
    with zipfile.ZipFile(first['zip']) as z:
        assert z.namelist() == ['data/README.md', 'data/SHA256SUMS.txt', 'data/datasets/a/x.csv']
        assert z.read('data/datasets/a/x.csv') == b'1'
    assert datacheck.package(data, tmp_path/'two.zip')['sha256'] == first['sha256']
    with pytest.raises(ValueError, match='never overwritten'): datacheck.package(data, tmp_path/'one.zip')
    with pytest.raises(ValueError, match='outside the data folder'): datacheck.package(data, data/'in.zip')
    (data/'datasets/a/x.csv').write_text('changed')
    with pytest.raises(ValueError, match='1 changed'): datacheck.package(data, tmp_path/'three.zip')
    assert not (tmp_path/'three.zip').exists()
