"""After a power cut or a restart no two piles may meet in a bin."""

import pytest

from cardsorter.bins import Bins
from cardsorter.machine import Machine, Refused
from cardsorter.memory import Memory
from cardsorter.settings import CHECK_ME, RingSettings


class App:
    def setups(self):
        return [{"id": 1, "name": "a", "piles": ["Fire", "Water"]}, {"id": 2, "name": "b", "piles": ["Keep", "Bulk"]}]

    def start(self, setup_id):
        return setup_id

    def finish(self, run_id):
        pass


def machine(path):
    return Machine(App(), lambda *a: (object(), object()), RingSettings(), memory=Memory(path))


def sort_some(path):
    m = machine(path)
    m.start(1, "raw")
    bins = m._sorter.bins
    bins.bins[15].pile = 1  # a spare one
    for number in (15, 2):
        bins.dropped(number)
        m._save(m._sorter)
    return m


def test_the_same_sort_goes_on_with_what_is_in_the_bins(tmp_path):
    sort_some(tmp_path / "bins.json")
    after = machine(tmp_path / "bins.json")
    assert after.status()["left_in"] == [2, 15]
    after.start(1, "raw")
    bins = after._sorter.bins.bins
    assert (bins[15].pile, bins[15].count, bins[15].ask) == (1, 1, True)


@pytest.mark.parametrize("setup, kind", [(2, "raw"), (1, "sleeved")])
def test_another_sort_waits_until_the_bins_are_empty(tmp_path, setup, kind):
    sort_some(tmp_path / "bins.json")
    after = machine(tmp_path / "bins.json")
    with pytest.raises(Refused, match="Empty them all"):
        after.start(setup, kind)
    after.all_emptied()
    after.start(setup, kind)
    assert after._sorter.bins.bins[15].pile is None


def test_a_broken_file_counts_as_not_empty(tmp_path):
    (tmp_path / "bins.json").write_text("{")
    m = machine(tmp_path / "bins.json")
    with pytest.raises(Refused):
        m.start(1, "raw")
    m.all_emptied()
    assert not machine(tmp_path / "bins.json").status()["unsure"]


def test_it_is_not_emptied_while_a_sort_is_open(tmp_path):
    with pytest.raises(Refused):
        sort_some(tmp_path / "bins.json").all_emptied()


def test_it_writes_now_and_then(tmp_path):
    memory, bins, wrote = Memory(tmp_path / "bins.json"), Bins([CHECK_ME, 1, 2], ["Fire"], 600), []
    memory._write = lambda what: wrote.append(what)
    bins.bin_for(1)
    for _ in range(100):
        bins.dropped(1)
        memory.save(["Fire"], "raw", bins)
    assert len(wrote) <= 7
