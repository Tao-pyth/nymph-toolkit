"""Acquire an explicit page from an owned HTTP fixture, then teach from its evidence."""

# SPDX-License-Identifier: Apache-2.0
import argparse
import asyncio
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading

from nymph_toolkit.adapter_packages import AdapterCatalog, start_configuration
from nymph_toolkit.contracts import Placement
from nymph_toolkit.contracts.memory import MEMORY_KEY
from nymph_toolkit.contracts.text_interaction import TEXT_INTERACTION_KEY
from nymph_toolkit.contracts.web import WEB_KEY

if __package__:
    from .adapter_zip_setup import adapter_selection, stage_official, write_configuration
    from .interaction_setup import group_at
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from adapter_zip_setup import adapter_selection, stage_official, write_configuration
    from interaction_setup import group_at


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        data = '<p>猫 は 眠る</p><script>not observation text</script>'.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)


async def main(base, archive, text_archive):
    with tempfile.TemporaryDirectory(prefix="ntk-web-demo-") as directory:
        root = Path(directory).resolve()
        catalog = AdapterCatalog(root / "composition")
        web = stage_official(catalog, archive, "ntk.web")
        text = stage_official(catalog, text_archive, "ntk.text_interaction")
        write_configuration(
            catalog, adapter_selection("web", web, Placement.PROCESS,
                                       dependencies={"memory_module_id": "memory"},
                                       settings={"allowed_origins": [base]}),
            adapter_selection("text", text, Placement.PROCESS,
                              dependencies={"memory_module_id": "memory", "cognition_module_id": "cognition"},
                              settings={}),
        )
        def make_group():
            return group_at(root, inputs=Placement.PROCESS, storage=Placement.LOCAL, web_from_zip=True, text_from_zip=True)
        async with start_configuration(catalog, make_group) as active:
            group = active.group
            client = group.client("requester")
            for key, provider in ((WEB_KEY,"web"),(TEXT_INTERACTION_KEY,"text"),(MEMORY_KEY,"memory")):
                await client.bind(key,provider,timeout=5)
            saved = await client.invoke(WEB_KEY,"ingest",dict(url=base+"/page",record_id="page",kind="experience",source_kind="observed",occurred_at="2026-11-24T00:00:00Z"),timeout=10)
            assert isinstance(saved,dict), repr(saved)
            record = await client.invoke(MEMORY_KEY,"get","page",timeout=5)
            assert record["content"] == "猫 は 眠る", record
            assert json.loads(record["source"])["url"] == base+"/page"
            before = await client.invoke(TEXT_INTERACTION_KEY,"inspect","猫",timeout=5)
            assert not before["known"]
            learned = await client.invoke(TEXT_INTERACTION_KEY,"learn","page",tokens=["猫","は","眠る"],concepts=["sleep"],timeout=10)
            assert isinstance(learned,dict), repr(learned)
            after = await client.invoke(TEXT_INTERACTION_KEY,"inspect","猫",timeout=5)
            assert after["count"] == 1 and after["concepts"][0]["label"] == "sleep"
        assert all(group.process(name).cleanup_confirmed for name in group.modules)
    print("PASS: Web HTML extraction, provenance, Memory, explicit learning, cleanup")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter-zip", type=Path, required=True, help="Official Web ZIP")
    parser.add_argument("--text-adapter-zip", type=Path, required=True, help="Official Text Interaction ZIP")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1",0),Page)
    runner = threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
    runner.start()
    try: asyncio.run(main("http://127.0.0.1:"+str(server.server_port), args.adapter_zip, args.text_adapter_zip))
    finally:
        server.shutdown(); server.server_close(); runner.join()
