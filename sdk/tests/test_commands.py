# sdk/tests/test_commands.py
import json
from zjdroid_agent.commands import (DumpDexInfo, DumpClass, BackSmali,
                                    DumpDex, DumpMem, DumpHeap, InvokeLua)

def parse(cmd):
    return json.loads(cmd.to_json())

def test_dump_dexinfo_has_action():
    assert parse(DumpDexInfo()) == {"action": "dump_dexinfo"}

def test_dump_class_carries_dexpath():
    assert parse(DumpClass(dexpath="/data/x.dex"))["dexpath"] == "/data/x.dex"

def test_backsmali_action_field():
    assert parse(BackSmali(dexpath="/x.dex"))["action"] == "backsmali"

def test_dump_dex_no_extra_fields():
    d = parse(DumpDex(dexpath="/y.dex"))
    assert d == {"dexpath": "/y.dex", "action": "dump_dexfile"}

def test_dump_mem_types():
    # 服务端解析的 key 是 startaddr；旧的 start 会让服务端抛 JSONException。
    d = parse(DumpMem(startaddr=100, length=10))
    assert isinstance(d["startaddr"], int) and d["length"] == 10
    assert "start" not in d


def test_dump_mem_matches_server_contract():
    # 与 CommandHandlerParser 中 PARAM_START_DUMP_MEMERY = "startaddr" 对齐
    assert parse(DumpMem(startaddr=4096, length=64)) == {
        "action": "dump_mem", "startaddr": 4096, "length": 64,
    }

def test_dump_heap_minimal():
    assert parse(DumpHeap()) == {"action": "dump_heap"}

def test_invoke_lua_filepath():
    assert parse(InvokeLua(filepath="/sdcard/a.lua"))["filepath"] == "/sdcard/a.lua"

def test_json_is_compact_no_spaces():
    assert " " not in DumpDexInfo().to_json()
