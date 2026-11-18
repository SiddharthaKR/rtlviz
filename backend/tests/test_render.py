import json
from pathlib import Path
import re
from urllib.parse import unquote

from rtlviz import render


def inventory(tmp_path):
    source = tmp_path / "src # (name).sv"
    source.write_text("module top;\n  reg q;\nendmodule\n")
    location = {"file": str(source), "line": 2, "col": 3}
    top = {
        "name": "top", "base_name": "top", "src": location, "blackbox": False,
        "parameters": {"B": "1", "A": "0"}, "parameter_source": "elaborated",
        "ports": [
            {"name": "z", "direction": "input", "width": 1, "signed": False, "src": location},
            {"name": "a|<b>`", "direction": "output", "width": 4, "signed": True, "src": None},
        ],
        "registers": [
            {"id": "$reg", "q": "q[3:0]", "width": 4, "clock": "clk", "edge": "pos",
             "reset_kind": "sync", "reset_net": "rst_n", "reset_active": 0, "reset_value": "0",
             "enable": "en", "enable_active": 1, "src": location},
        ],
        "instances": [], "warnings": [],
    }
    return {
        "top": "top", "modules": {"top": top}, "scope": "full", "frontend": "verilog",
        "requested_frontend": "auto", "status": "fresh", "based_on_revision": "old",
        "current_revision": "old", "warnings": [], "changed_files": [], "split_results": [],
    }


def test_inventory_order_links_and_escaping(tmp_path):
    design = inventory(tmp_path)
    out = tmp_path / "docs"
    page = Path(render.render_design(design, out)["top"])
    body = page.read_text()
    assert body.index("| z |") < body.index("| a&#124;&lt;b&gt;&#96; |")
    assert body.index("| A |") < body.index("| B |")
    assert "q&#91;3:0&#93;" in body
    assert "sync" in body and "rst&#95;n" in body
    assert "parent context not applied" in body and "inventory only" in body
    assert "Reset assumption" in body and "unavailable" in body
    links = re.findall(r"\]\(([^\s]+)#L(\d+)\)", body)
    assert links and all(line == "2" for _, line in links)
    for relative, _ in links:
        assert (page.parent / unquote(relative)).resolve() == Path(design["modules"]["top"]["src"]["file"])
    assert json.loads((out / "design_ir.json").read_text()) == design


def test_deterministic_render_preserves_notes(tmp_path):
    design = inventory(tmp_path)
    out = tmp_path / "docs"
    page = Path(render.render_design(design, out)["top"])
    manual = b"<!-- MANUAL:BEGIN summary -->\r\nEdited summary   \r\n<!-- MANUAL:END -->"
    page.write_bytes(page.read_bytes().replace(
        b"<!-- MANUAL:BEGIN summary -->\n<!-- MANUAL:END -->", manual
    ) + b"\nAdditional prose outside generated regions.\r\n")
    initial = {path.name: path.read_bytes() for path in out.iterdir()}
    render.render_design(design, out)
    assert initial == {path.name: path.read_bytes() for path in out.iterdir()}
    design["modules"]["top"]["parameters"]["B"] = "2"
    render.render_design(design, out)
    assert manual in page.read_bytes()
    assert page.read_bytes().endswith(b"Additional prose outside generated regions.\r\n")
    assert "| B | 2 |" in page.read_text()


def test_stale_module_marks_old_source_lines(tmp_path):
    design = inventory(tmp_path)
    source = design["modules"]["top"]["src"]["file"]
    design["modules"]["top"].update(
        status="failed", based_on_revision="module-old", current_revision="module-new",
        changed_files=[source], error=f"{source}:4: invalid declaration",
    )
    out = tmp_path / "docs"
    page = Path(render.render_design(design, out)["top"])
    body = page.read_text()
    assert 'based_on_revision: "module-old"' in body
    assert 'current_revision: "module-new"' in body
    assert "Stale: elaboration failed for module-new" in body
    assert "line refs from module-old; file changed" in body
    assert "invalid declaration" in body
    assert "stale" in (out / "index.md").read_text()


def test_split_instance_links_to_independent_child_page(tmp_path):
    design = inventory(tmp_path)
    signature, child = "$generated/child", "$split/child"
    top = design["modules"]["top"]
    design["modules"][signature] = {**top, "name": signature, "blackbox": True, "registers": []}
    design["modules"][child] = {**top, "name": child, "frontend": "slang"}
    top["instances"] = [{
        "name": "u|pwm", "module": signature, "parameters": {"WIDTH": "4"},
        "connections": {}, "src": None, "blackbox": True, "reason": "split elaboration",
    }]
    design["split_results"] = [{
        "module": "child", "frontend": "slang", "parent_type": signature, "child_key": child,
    }]
    pages = render.render_design(design, tmp_path / "docs")
    assert set(pages) == {'top', child}
    top_page = Path(pages["top"]).read_text()
    child_page = Path(pages[child])
    assert child_page.parent == Path(pages["top"]).parent
    assert f"]({child_page.name})" in top_page
    assert "u&#124;pwm" in top_page and "blackbox" in top_page
    for page in pages.values():
        body = Path(page).read_text()
        assert "design elaborated in parts" in body
        assert "verilog (primary), slang (child)" in body
    assert 'frontend: "slang"' in child_page.read_text()


def test_first_failure_has_no_inventory_facts(tmp_path):
    design = inventory(tmp_path)
    design.update(status="failed", based_on_revision=None, error="Invalid syntax")
    page = Path(render.render_design(design, tmp_path / "docs")["top"])
    body = page.read_text()
    assert "Invalid syntax" in body
    assert "## Ports" not in body and "## Registers" not in body


def test_unknown_signedness_and_unavailable_parameters_are_not_negative_claims(tmp_path):
    design = inventory(tmp_path)
    module = design['modules']['top']
    module.update(parameters={}, parameter_source='unavailable')
    module['ports'][0]['signed'] = None
    body = Path(render.render_design(design, tmp_path / 'docs')['top']).read_text()
    assert '| z | input | 1 | unknown |' in body
    section = body.split('## Parameters', 1)[1].split('<!-- GEN:END', 1)[0]
    assert 'Unavailable' in section and 'None.' not in section


def test_ports_sort_by_source_location_with_stable_unknown_fallback(tmp_path):
    design = inventory(tmp_path)
    module = design['modules']['top']
    template = module['ports'][0]
    src = template['src']
    module['ports'] = [
        {**template, 'name': 'later', 'src': {**src, 'line': 3}},
        {**template, 'name': 'unknown_b', 'src': None},
        {**template, 'name': 'second', 'src': {**src, 'line': 2, 'col': 9}},
        {**template, 'name': 'first', 'src': {**src, 'line': 2, 'col': 3}},
        {**template, 'name': 'unknown_a', 'src': None},
    ]
    body = Path(render.render_design(design, tmp_path / 'docs')['top']).read_text()
    names = ['first', 'second', 'later', 'unknown&#95;b', 'unknown&#95;a']
    assert [body.index('| ' + name + ' |') for name in names] == sorted(body.index('| ' + name + ' |') for name in names)


def test_internal_control_names_are_labeled_without_changing_ir(tmp_path):
    design = inventory(tmp_path)
    register = design['modules']['top']['registers'][0]
    internal = '$auto$simple.cc:230:make_patterns_logic$360'
    register.update(reset_net=internal, enable=internal)
    body = Path(render.render_design(design, tmp_path / 'docs')['top']).read_text()
    assert body.count('derived logic (yosys $auto$simple.cc:230:make&#95;patterns&#95;logic$360)') == 2
    assert register['reset_net'] == register['enable'] == internal
