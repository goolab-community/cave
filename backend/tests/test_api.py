import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from email.message import Message

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from backend.app import images
from backend.app.db import get_db
from backend.app.main import app


def test_health(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}


def test_milestone_1_acceptance(lab):
    """README Milestone 1: variant-aware search over split stock."""
    pieces = lab.unit("pcs", "Pieces")
    metres = lab.unit("m", "Metres", continuous=True)
    resistors = lab.post("/categories", {"name": "Resistors"})
    shelf = lab.shelf()
    box_a = lab.box(shelf["id"], description="SMD resistors", mixed=True)
    box_b = lab.box(shelf["id"], description="0805 reserve")
    box_c = lab.box(shelf["id"], description="Bench")

    def resistor(package):
        return lab.item(
            f"10 kΩ resistor {package}",
            pieces["id"],
            category_id=resistors["id"],
            specifications=[
                {"name": "Value", "value": "10 kΩ"},
                {"name": "Tolerance", "value": "1%"},
                {"name": "Package", "value": package},
            ],
        )

    r0805, r0603 = resistor("0805"), resistor("0603")
    multimeter = lab.item("Digital multimeter", pieces["id"])
    wire = lab.item("Hookup wire", metres["id"])

    lab.place(r0805["id"], box_a["id"], 84)
    lab.place(r0805["id"], box_b["id"], 500)
    lab.place(r0603["id"], box_a["id"], 120)
    lab.place(multimeter["id"], box_c["id"], 1)
    lab.place(wire["id"], box_c["id"], "12.5")

    for query in ("10k 0805", "10K 0805", "10 kΩ 0805", "10 kOhm 0805"):
        results = lab.search(query)
        assert [r["item"]["id"] for r in results] == [r0805["id"]], query
        locations = {loc["box"]["code"]: loc["quantity"] for loc in results[0]["locations"]}
        assert locations == {box_a["code"]: "84", box_b["code"]: "500"}
        assert results[0]["item"]["total_quantity"] == "584"
        assert results[0]["locations"][0]["box"]["location"]["rack"]["name"] == "R1"

    assert lab.search("multimeter")[0]["item"]["stock_unit"]["code"] == "pcs"
    assert lab.search("hookup")[0]["locations"][0]["quantity"] == "12.5"


def test_receive_and_use_change_only_one_placement(lab):
    unit = lab.unit()
    shelf = lab.shelf()
    item = lab.item("Widget", unit["id"])
    first = lab.place(item["id"], lab.box(shelf["id"])["id"], 10)
    second = lab.place(item["id"], lab.box(shelf["id"])["id"], 10)

    assert lab.adjust(first["id"], -4)["quantity"] == "6"
    assert lab.adjust(first["id"], 3)["quantity"] == "9"
    assert lab.client.get(f"/api/v1/stock-entries/{second['id']}").json()["quantity"] == "10"
    assert lab.client.get(f"/api/v1/items/{item['id']}").json()["total_quantity"] == "19"

    history = lab.client.get(f"/api/v1/stock-entries/{first['id']}/adjustments").json()
    assert [(h["amount"], h["resulting_quantity"]) for h in history] == [
        ("3", "9"),
        ("-4", "6"),
        ("10", "10"),
    ]


def test_withdrawal_exceeding_stock_is_rejected(lab):
    unit = lab.unit()
    item = lab.item("Widget", unit["id"])
    entry = lab.place(item["id"], lab.box(lab.shelf()["id"])["id"], 1)
    lab.adjust(entry["id"], -2, status=409)
    assert lab.client.get(f"/api/v1/stock-entries/{entry['id']}").json()["quantity"] == "1"
    lab.adjust(entry["id"], 0, status=422)


def test_concurrent_withdrawals_cannot_overdraw(lab, session_factory):
    unit = lab.unit()
    item = lab.item("Widget", unit["id"])
    entry = lab.place(item["id"], lab.box(lab.shelf()["id"])["id"], 100)

    def withdraw(_):
        return lab.client.post(
            f"/api/v1/stock-entries/{entry['id']}/adjustments", json={"amount": "-30"}
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(withdraw, range(8)))

    assert statuses.count(200) == 3
    assert statuses.count(409) == 5
    assert lab.client.get(f"/api/v1/stock-entries/{entry['id']}").json()["quantity"] == "10"


def test_count_units_require_whole_numbers(lab):
    pieces = lab.unit()
    metres = lab.unit("m", "Metres", continuous=True)
    box = lab.box(lab.shelf()["id"])
    screw = lab.item("Screw", pieces["id"])
    wire = lab.item("Wire", metres["id"])

    lab.post(
        "/stock-entries",
        {"item_id": screw["id"], "box_id": box["id"], "quantity": "1.5"},
        status=422,
    )
    entry = lab.place(wire["id"], box["id"], "1.25")
    assert lab.adjust(entry["id"], "-0.75")["quantity"] == "0.5"
    lab.post(
        "/stock-entries",
        {"item_id": screw["id"], "box_id": box["id"], "quantity": "-1"},
        status=422,
    )


def test_zero_stock_and_unplaced_items_remain_searchable(lab):
    unit = lab.unit()
    box = lab.box(lab.shelf()["id"])
    used_up = lab.item("Fuse 2A", unit["id"])
    unplaced = lab.item("Fuse holder", unit["id"])
    entry = lab.place(used_up["id"], box["id"], 2)
    assert lab.adjust(entry["id"], -2)["quantity"] == "0"

    results = {r["item"]["name"]: r for r in lab.search("fuse")}
    assert results["Fuse 2A"]["available"] is False
    assert results["Fuse 2A"]["locations"][0]["quantity"] == "0"
    assert results["Fuse holder"]["available"] is False
    assert results["Fuse holder"]["locations"] == []
    assert unplaced["placement_count"] == 0


def test_available_results_come_first(lab):
    unit = lab.unit()
    box = lab.box(lab.shelf()["id"])
    lab.item("Apple fuse", unit["id"])
    stocked = lab.item("Zebra fuse", unit["id"])
    lab.place(stocked["id"], box["id"], 1)
    assert [r["item"]["name"] for r in lab.search("fuse")] == ["Zebra fuse", "Apple fuse"]


def test_duplicate_placement_is_rejected_but_compartments_are_independent(lab):
    unit = lab.unit()
    box = lab.box(lab.shelf()["id"])
    item = lab.item("Widget", unit["id"])
    c1 = lab.post(f"/boxes/{box['code']}/compartments", {"name": "c1"})
    c2 = lab.post(f"/boxes/{box['code']}/compartments", {"name": "C2"})
    assert c1["name"] == "C1"

    lab.place(item["id"], box["id"], 1)
    lab.post("/stock-entries", {"item_id": item["id"], "box_id": box["id"]}, status=409)
    lab.place(item["id"], box["id"], 1, compartment_id=c1["id"])
    lab.place(item["id"], box["id"], 1, compartment_id=c2["id"])
    lab.post(
        "/stock-entries",
        {"item_id": item["id"], "box_id": box["id"], "compartment_id": c1["id"]},
        status=409,
    )

    other_box = lab.box(box["location"]["shelf"]["id"])
    lab.post(
        "/stock-entries",
        {"item_id": item["id"], "box_id": other_box["id"], "compartment_id": c1["id"]},
        status=422,
    )


def test_compartments_can_be_renamed_and_unused_ones_removed(lab):
    unit = lab.unit()
    box = lab.box(lab.shelf()["id"])
    other_box = lab.box(box["location"]["shelf"]["id"])
    base = f"/api/v1/boxes/{box['code']}/compartments"
    c1 = lab.post(f"/boxes/{box['code']}/compartments", {"name": "C1"})
    c2 = lab.post(f"/boxes/{box['code']}/compartments", {"name": "C2"})
    spare = lab.post(f"/boxes/{box['code']}/compartments", {"name": "C9"})
    entry = lab.place(lab.item("Widget", unit["id"])["id"], box["id"], 5, compartment_id=c1["id"])

    # Renaming keeps the placement, which references the Compartment by id.
    response = lab.client.patch(f"{base}/{c1['id']}", json={"name": "c4"})
    assert response.status_code == 200
    assert response.json() == {"id": c1["id"], "name": "C4"}
    contents = lab.client.get(f"/api/v1/boxes/{box['code']}").json()["contents"]
    assert [(e["id"], e["compartment"]["name"]) for e in contents] == [(entry["id"], "C4")]

    assert lab.client.patch(f"{base}/{c2['id']}", json={"name": "C4"}).status_code == 409
    assert lab.client.patch(f"{base}/{c2['id']}", json={"name": " "}).status_code == 422

    # Only Compartments that never held stock can be removed, even at zero quantity.
    lab.adjust(entry["id"], -5)
    assert lab.client.delete(f"{base}/{c1['id']}").status_code == 409
    assert lab.client.delete(f"{base}/{spare['id']}").status_code == 204
    compartments = lab.client.get(f"/api/v1/boxes/{box['code']}").json()["compartments"]
    assert [c["name"] for c in compartments] == ["C2", "C4"]

    # A Compartment is addressed through its own Box.
    other = f"/api/v1/boxes/{other_box['code']}/compartments/{c2['id']}"
    assert lab.client.patch(other, json={"name": "X"}).status_code == 404
    assert lab.client.delete(other).status_code == 404
    assert lab.client.delete(f"{base}/{spare['id']}").status_code == 404


def test_removed_box_keeps_its_id_and_history_and_can_be_restored(lab):
    unit = lab.unit()
    shelf = lab.shelf()
    keep = lab.box(shelf["id"])
    box = lab.box(shelf["id"], description="Old parts")
    compartment = lab.post(f"/boxes/{box['code']}/compartments", {"name": "C1"})
    item = lab.item("Widget", unit["id"])
    entry = lab.place(item["id"], box["id"], 3, compartment_id=compartment["id"])
    base = f"/api/v1/boxes/{box['code']}"

    # A Box that still holds stock cannot be removed.
    assert lab.client.post(f"{base}/remove").status_code == 409
    lab.adjust(entry["id"], -3)
    response = lab.client.post(f"{base}/remove")
    assert response.status_code == 200
    assert response.json()["removed_at"] is not None
    assert lab.client.post(f"{base}/remove").status_code == 409

    # It leaves the hierarchy, search, and Item placements...
    tree = lab.client.get("/api/v1/locations").json()
    assert [b["code"] for b in tree[0]["racks"][0]["shelves"][0]["boxes"]] == [keep["code"]]
    assert lab.search("widget")[0]["locations"] == []
    assert lab.client.get(f"/api/v1/items/{item['id']}").json()["placements"] == []

    # ...but its page, contents, and history stay readable.
    detail = lab.client.get(base).json()
    assert detail["removed_at"] is not None
    assert [(e["id"], e["quantity"]) for e in detail["contents"]] == [(entry["id"], "0")]
    adjustments = lab.client.get(f"/api/v1/stock-entries/{entry['id']}/adjustments").json()
    assert len(adjustments) == 2

    # It rejects every change until restored.
    assert lab.client.patch(base, json={"description": "x"}).status_code == 409
    assert lab.client.post(f"{base}/compartments", json={"name": "C2"}).status_code == 409
    c1 = f"{base}/compartments/{compartment['id']}"
    assert lab.client.patch(c1, json={"name": "C3"}).status_code == 409
    lab.adjust(entry["id"], 1, status=409)
    other = lab.item("Gadget", unit["id"])
    lab.post("/stock-entries", {"item_id": other["id"], "box_id": box["id"]}, status=409)

    # Its ID is never generated again.
    assert lab.box(shelf["id"])["code"] != box["code"]
    lab.post("/boxes", {"shelf_id": shelf["id"], "code": box["code"]}, status=409)

    restored = lab.client.post(f"{base}/restore").json()
    assert restored["removed_at"] is None
    assert lab.adjust(entry["id"], 1)["quantity"] == "1"
    assert lab.search("widget")[0]["locations"][0]["box"]["code"] == box["code"]


def test_box_ids_are_generated_unique_and_permanent(lab):
    shelf = lab.shelf()
    assert lab.box(shelf["id"])["code"] == "B001"
    assert lab.box(shelf["id"], code="b017")["code"] == "B017"
    assert lab.box(shelf["id"])["code"] == "B018"
    lab.post("/boxes", {"shelf_id": shelf["id"], "code": "B017"}, status=409)
    lab.post("/boxes", {"shelf_id": shelf["id"], "code": "bad id!"}, status=422)

    rack = lab.post("/racks", {"room_id": shelf["rack_id"], "name": "R2"})
    other_shelf = lab.post("/shelves", {"rack_id": rack["id"], "name": "S3"})
    response = lab.client.patch(
        "/api/v1/boxes/b017",
        json={"shelf_id": other_shelf["id"], "description": "SMD resistors", "code": "X"},
    )
    assert response.status_code == 200
    moved = response.json()
    assert moved["code"] == "B017"
    assert moved["location"]["shelf"]["name"] == "S3"
    assert moved["location"]["rack"]["name"] == "R2"


def test_category_usage_and_removal_uncategorises_items(lab):
    unit = lab.unit()
    resistors = lab.post("/categories", {"name": "Resistors"})
    tools = lab.post("/categories", {"name": "Tools"})
    names = ["r7", "R1", "r3", "R6", "r2", "r5", "R4"]
    items = {n: lab.item(n, unit["id"], category_id=resistors["id"]) for n in names}
    lab.post(f"/items/{items['r2']['id']}/archive", {}, status=200)
    meter = lab.item("Multimeter", unit["id"], category_id=tools["id"])

    usage = lab.client.get(f"/api/v1/categories/{resistors['id']}/usage").json()
    assert usage["total"] == 7
    # Active Items first, then by name case-insensitively; at most five examples.
    assert [i["name"] for i in usage["items"]] == ["R1", "r3", "R4", "r5", "R6"]
    unused = lab.post("/categories", {"name": "Unused"})
    assert lab.client.get(f"/api/v1/categories/{unused['id']}/usage").json() == {
        "total": 0,
        "items": [],
        "subcategories": [],
    }

    assert lab.client.delete(f"/api/v1/categories/{resistors['id']}").status_code == 204
    assert [c["name"] for c in lab.client.get("/api/v1/categories").json()] == ["Tools", "Unused"]
    for item in items.values():
        assert lab.client.get(f"/api/v1/items/{item['id']}").json()["category"] is None
    assert lab.client.get(f"/api/v1/items/{meter['id']}").json()["category"]["name"] == "Tools"

    assert lab.client.delete(f"/api/v1/categories/{resistors['id']}").status_code == 404
    assert lab.client.get(f"/api/v1/categories/{resistors['id']}/usage").status_code == 404


def _categories(lab):
    return [(c["path"], c["parent_id"]) for c in lab.client.get("/api/v1/categories").json()]


def _move(lab, category, parent, status=200, **changes):
    response = lab.client.patch(
        f"/api/v1/categories/{category['id']}",
        json={"parent_id": parent["id"] if parent else None, **changes},
    )
    assert response.status_code == status, response.text
    return response.json()


def test_categories_form_a_tree_at_most_three_levels_deep(lab):
    passives = lab.post("/categories", {"name": "Passives"})
    resistors = lab.post("/categories", {"name": "Resistors", "parent_id": passives["id"]})
    smd = lab.post("/categories", {"name": "SMD", "parent_id": resistors["id"]})
    assert smd["path"] == ["Passives", "Resistors", "SMD"]
    assert smd["parent_id"] == resistors["id"]
    lab.post("/categories", {"name": "0805", "parent_id": smd["id"]}, status=422)
    lab.post("/categories", {"name": "Orphan", "parent_id": 9999}, status=422)

    capacitors = lab.post("/categories", {"name": "Capacitors", "parent_id": passives["id"]})
    tools = lab.post("/categories", {"name": "Tools"})
    # Tree order: parents before children, siblings by name.
    assert _categories(lab) == [
        (["Passives"], None),
        (["Passives", "Capacitors"], passives["id"]),
        (["Passives", "Resistors"], passives["id"]),
        (["Passives", "Resistors", "SMD"], resistors["id"]),
        (["Tools"], None),
    ]

    # Moving keeps the whole subtree within three levels.
    _move(lab, resistors, capacitors, status=422)
    _move(lab, tools, smd, status=422)
    assert _move(lab, tools, resistors)["path"] == ["Passives", "Resistors", "Tools"]
    assert _move(lab, tools, None)["path"] == ["Tools"]
    # A Category cannot move inside itself or its own subtree.
    _move(lab, passives, passives, status=422)
    _move(lab, passives, smd, status=422)
    # Renaming alone keeps the parent.
    response = lab.client.patch(f"/api/v1/categories/{smd['id']}", json={"name": "Surface mount"})
    assert response.json()["path"] == ["Passives", "Resistors", "Surface mount"]


def test_category_names_are_unique_among_siblings_and_along_a_branch(lab):
    passives = lab.post("/categories", {"name": "Passives"})
    resistors = lab.post("/categories", {"name": "Resistors", "parent_id": passives["id"]})
    capacitors = lab.post("/categories", {"name": "Capacitors", "parent_id": passives["id"]})
    smd = lab.post("/categories", {"name": "SMD", "parent_id": resistors["id"]})

    # Siblings: case-insensitive, at the top level too.
    lab.post("/categories", {"name": "passives"}, status=409)
    lab.post("/categories", {"name": "RESISTORS", "parent_id": passives["id"]}, status=409)
    rename = lab.client.patch(f"/api/v1/categories/{capacitors['id']}", json={"name": "resistors"})
    assert rename.status_code == 409
    # The same name is fine under different parents...
    lab.post("/categories", {"name": "SMD", "parent_id": capacitors["id"]})
    # ...but never repeated along one branch, above or below.
    lab.post("/categories", {"name": "Passives", "parent_id": resistors["id"]}, status=409)
    rename = lab.client.patch(f"/api/v1/categories/{passives['id']}", json={"name": "smd"})
    assert rename.status_code == 409
    # Moving checks the moved subtree against its new ancestors and siblings.
    kits = lab.post("/categories", {"name": "Kits"})
    lab.post("/categories", {"name": "Passives", "parent_id": kits["id"]})
    _move(lab, kits, passives, status=409)
    _move(lab, smd, capacitors, status=409)
    assert _move(lab, smd, None)["path"] == ["SMD"]


def test_category_filter_search_and_removal_follow_the_tree(lab):
    unit = lab.unit()
    passives = lab.post("/categories", {"name": "Passives"})
    resistors = lab.post("/categories", {"name": "Resistors", "parent_id": passives["id"]})
    smd = lab.post("/categories", {"name": "SMD", "parent_id": resistors["id"]})
    tools = lab.post("/categories", {"name": "Tools"})
    loose = lab.item("Loose passive", unit["id"], category_id=passives["id"])
    chip = lab.item("10k chip", unit["id"], category_id=smd["id"])
    lab.item("Tweezers", unit["id"], category_id=tools["id"])

    def filtered(category):
        page = lab.client.get("/api/v1/items", params={"category_id": category["id"]}).json()
        return [i["name"] for i in page["items"]]

    # A Category's Items include its subcategories' Items.
    assert filtered(passives) == ["10k chip", "Loose passive"]
    assert filtered(resistors) == ["10k chip"]
    assert lab.client.get(f"/api/v1/items/{chip['id']}").json()["category"]["path"] == [
        "Passives",
        "Resistors",
        "SMD",
    ]
    assert [r["item"]["id"] for r in lab.search("passives 10k")] == [chip["id"]]

    usage = lab.client.get(f"/api/v1/categories/{passives['id']}/usage").json()
    assert usage["total"] == 1
    assert [c["name"] for c in usage["subcategories"]] == ["Resistors"]

    # Removing a Category moves its subcategories up; its own Items become Uncategorised.
    assert lab.client.delete(f"/api/v1/categories/{passives['id']}").status_code == 204
    assert _categories(lab) == [
        (["Resistors"], None),
        (["Resistors", "SMD"], resistors["id"]),
        (["Tools"], None),
    ]
    assert lab.client.get(f"/api/v1/items/{loose['id']}").json()["category"] is None
    assert lab.client.get(f"/api/v1/items/{chip['id']}").json()["category"]["path"] == [
        "Resistors",
        "SMD",
    ]

    # Rejected when a subcategory would land next to a sibling with the same name.
    lab.post("/categories", {"name": "smd"})
    response = lab.client.delete(f"/api/v1/categories/{resistors['id']}")
    assert response.status_code == 409
    assert "SMD" in response.json()["detail"]


def test_items_are_editable_and_paginated(lab):
    unit = lab.unit()
    category = lab.post("/categories", {"name": "Passives"})
    lab.post("/categories", {"name": "passives"}, status=409)
    created = [lab.item(f"Part {n}", unit["id"]) for n in range(5)]

    response = lab.client.put(
        f"/api/v1/items/{created[0]['id']}",
        json={
            "name": "Part zero",
            "stock_unit_id": unit["id"],
            "category_id": category["id"],
            "aliases": ["P0", "P0"],
            "specifications": [{"name": "Package", "value": "0402"}],
        },
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["aliases"] == ["P0"]
    assert updated["category"]["name"] == "Passives"
    assert lab.search("p0 0402")[0]["item"]["id"] == created[0]["id"]

    page = lab.client.get("/api/v1/items", params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 5
    assert len(page["items"]) == 2


def test_item_datasheet_and_marketplace_links(lab):
    unit = lab.unit()
    links = [
        {"name": "LCSC", "url": "https://www.lcsc.com/product-detail/C17414.html"},
        {"name": "Mouser", "url": "https://www.mouser.com/ProductDetail/603-RC0805FR-0710KL"},
        {"name": "AliExpress", "url": "http://aliexpress.com/item/1.html"},
    ]
    item = lab.item(
        "10 kΩ resistor 0805",
        unit["id"],
        datasheet_url=" https://www.yageo.com/upload/media/product/RC_Datasheet.pdf ",
        marketplace_links=links,
    )
    assert item["datasheet_url"] == "https://www.yageo.com/upload/media/product/RC_Datasheet.pdf"
    assert item["marketplace_links"] == links
    assert lab.client.get(f"/api/v1/items/{item['id']}").json()["marketplace_links"] == links
    assert lab.search("10k 0805")[0]["item"]["datasheet_url"] == item["datasheet_url"]

    # Saving replaces the links; omitting them clears them.
    response = lab.client.put(
        f"/api/v1/items/{item['id']}",
        json={"name": item["name"], "stock_unit_id": unit["id"], "marketplace_links": links[:1]},
    )
    assert response.status_code == 200
    assert response.json()["marketplace_links"] == links[:1]
    assert response.json()["datasheet_url"] is None


def test_item_links_must_be_web_urls_and_at_most_three(lab):
    unit = lab.unit()
    for url in ("javascript:alert(1)", "ftp://example.com/a.pdf", "www.example.com", "https://"):
        lab.item("Part", unit["id"], datasheet_url=url, status=422)
        lab.item("Part", unit["id"], marketplace_links=[{"name": "Shop", "url": url}], status=422)
    lab.item(
        "Part", unit["id"], marketplace_links=[{"name": "", "url": "https://a.example"}], status=422
    )
    four = [{"name": f"Shop {n}", "url": f"https://shop{n}.example"} for n in range(4)]
    lab.item("Part", unit["id"], marketplace_links=four, status=422)


def test_stock_unit_cannot_change_after_placement(lab):
    pieces = lab.unit()
    metres = lab.unit("m", "Metres", continuous=True)
    item = lab.item("Wire", pieces["id"])
    lab.place(item["id"], lab.box(lab.shelf()["id"])["id"], 0)
    response = lab.client.put(
        f"/api/v1/items/{item['id']}", json={"name": "Wire", "stock_unit_id": metres["id"]}
    )
    assert response.status_code == 409


def test_archive_instead_of_delete_when_stock_history_exists(lab):
    unit = lab.unit()
    box = lab.box(lab.shelf()["id"])
    stocked = lab.item("Old part", unit["id"])
    lab.place(stocked["id"], box["id"], 3)
    never_stocked = lab.item("Typo part", unit["id"])

    assert lab.client.delete(f"/api/v1/items/{stocked['id']}").status_code == 409
    assert lab.client.delete(f"/api/v1/items/{never_stocked['id']}").status_code == 204

    lab.post(f"/items/{stocked['id']}/archive", {}, status=200)
    assert lab.search("old part") == []
    assert lab.client.get("/api/v1/items").json()["total"] == 0
    assert lab.client.get("/api/v1/items", params={"include_archived": True}).json()["total"] == 1
    lab.post("/stock-entries", {"item_id": stocked["id"], "box_id": box["id"]}, status=409)

    box_contents = lab.client.get(f"/api/v1/boxes/{box['code']}").json()["contents"]
    assert box_contents[0]["item"]["archived"] is True

    lab.post(f"/items/{stocked['id']}/restore", {}, status=200)
    assert len(lab.search("old part")) == 1


def test_location_tree(lab):
    shelf = lab.shelf()
    lab.box(shelf["id"], description="Fuses")
    tree = lab.client.get("/api/v1/locations").json()
    assert tree[0]["name"] == "Main lab"
    assert tree[0]["racks"][0]["shelves"][0]["boxes"][0]["description"] == "Fuses"
    lab.post("/rooms", {"name": "Main lab"}, status=409)
    response = lab.client.patch(f"/api/v1/rooms/{tree[0]['id']}", json={"name": "Lab 1"})
    assert response.json()["name"] == "Lab 1"


def test_seed_data_satisfies_acceptance_search(session_factory, monkeypatch):
    from backend import seed

    monkeypatch.setattr(seed, "SessionLocal", session_factory)
    seed.seed()
    seed.seed()  # idempotent

    def override_db():
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            results = client.get("/api/v1/search", params={"q": "10k 0805"}).json()
    finally:
        app.dependency_overrides.clear()
    assert len(results) == 1
    assert sorted(loc["box"]["code"] for loc in results[0]["locations"]) == ["B001", "B002"]
    assert Decimal(results[0]["item"]["total_quantity"]) == 584


def test_item_description(lab):
    unit = lab.unit()
    item = lab.item("Part", unit["id"], description="  Pull-up for I²C.\nKeep near the MCU.  ")
    assert item["description"] == "Pull-up for I²C.\nKeep near the MCU."
    fetched = lab.client.get(f"/api/v1/items/{item['id']}").json()
    assert fetched["description"] == item["description"]

    # Blank or omitted clears it; overlong text is rejected.
    response = lab.client.put(
        f"/api/v1/items/{item['id']}",
        json={"name": "Part", "stock_unit_id": unit["id"], "description": "   "},
    )
    assert response.json()["description"] is None
    lab.item("Part", unit["id"], description="x" * 2001, status=422)
    assert lab.item("Other", unit["id"])["description"] is None


WEBP = b"RIFF\x1a\x00\x00\x00WEBPVP8 " + bytes(14)
JPEG = b"\xff\xd8\xff\xe0" + bytes(16)


def test_item_image_upload_serve_replace_and_remove(lab):
    unit = lab.unit()
    item = lab.item("Widget", unit["id"])
    assert item["image_url"] is None
    path = f"/api/v1/items/{item['id']}/image"
    assert lab.client.get(path).status_code == 404

    uploaded = lab.client.put(path, content=WEBP, headers={"Content-Type": "image/webp"})
    assert uploaded.status_code == 200, uploaded.text
    url = uploaded.json()["image_url"]
    assert url.startswith(f"{path}?v=")
    assert lab.client.get(f"/api/v1/items/{item['id']}").json()["image_url"] == url

    served = lab.client.get(url)
    assert served.content == WEBP
    assert served.headers["content-type"] == "image/webp"
    assert "immutable" in served.headers["cache-control"]
    assert lab.client.get(path).headers["cache-control"] == "no-cache"
    etag = served.headers["etag"]
    assert lab.client.get(path, headers={"If-None-Match": etag}).status_code == 304

    # The stored type comes from the bytes, not the request header; the URL changes.
    replaced = lab.client.put(path, content=JPEG, headers={"Content-Type": "image/webp"})
    assert replaced.json()["image_url"] != url
    assert lab.client.get(path).headers["content-type"] == "image/jpeg"

    removed = lab.client.delete(path)
    assert removed.status_code == 200
    assert removed.json()["image_url"] is None
    assert lab.client.get(path).status_code == 404


def test_item_image_rejects_other_files_and_large_uploads(lab):
    item = lab.item("Widget", lab.unit()["id"])
    path = f"/api/v1/items/{item['id']}/image"
    assert lab.client.put(path, content=b"<svg></svg>").status_code == 415
    assert lab.client.put(path, content=b"").status_code == 415
    too_large = JPEG + bytes(256 * 1024)
    assert lab.client.put(path, content=too_large).status_code == 413
    assert lab.client.get(f"/api/v1/items/{item['id']}").json()["image_url"] is None
    assert lab.client.put("/api/v1/items/999/image", content=JPEG).status_code == 404


def test_item_image_url_in_search_and_box_contents(lab):
    item = lab.item("Widget", lab.unit()["id"])
    box = lab.box(lab.shelf()["id"])
    lab.place(item["id"], box["id"], 3)
    url = lab.client.put(f"/api/v1/items/{item['id']}/image", content=JPEG).json()["image_url"]

    result = lab.search("widget")[0]
    assert result["item"]["image_url"] == url
    assert result["locations"][0]["item"]["image_url"] == url
    contents = lab.client.get(f"/api/v1/boxes/{box['code']}").json()["contents"]
    assert contents[0]["item"]["image_url"] == url
    listed = lab.client.get("/api/v1/items").json()["items"]
    assert listed[0]["image_url"] == url


def test_deleting_an_item_deletes_its_image(lab):
    item = lab.item("Widget", lab.unit()["id"])
    path = f"/api/v1/items/{item['id']}/image"
    lab.client.put(path, content=JPEG)
    assert lab.client.delete(f"/api/v1/items/{item['id']}").status_code == 204
    assert lab.client.get(path).status_code == 404


class FakeResponse:
    def __init__(self, data: bytes, content_type: str):
        self.data = data
        self.headers = Message()
        self.headers["Content-Type"] = content_type

    def read(self, size: int = -1) -> bytes:
        return self.data if size < 0 else self.data[:size]

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_fetch_image_returns_a_dragged_in_picture(lab, monkeypatch):
    requested = []

    def open_url(request):
        requested.append(request)
        return FakeResponse(JPEG, "image/jpeg; charset=binary")

    monkeypatch.setattr(images, "open_url", open_url)
    response = lab.client.post("/api/v1/images/fetch", json={"url": "https://shop.example/r.jpg"})
    assert response.status_code == 200, response.text
    assert response.content == JPEG
    assert response.headers["content-type"] == "image/jpeg"
    assert requested[0].full_url == "https://shop.example/r.jpg"


def test_fetch_image_rejects_pages_svg_large_files_and_failures(lab, monkeypatch):
    def fetch(url="https://shop.example/x"):
        return lab.client.post("/api/v1/images/fetch", json={"url": url})

    assert fetch("file:///etc/passwd").status_code == 422
    assert fetch("javascript:alert(1)").status_code == 422

    responses = {
        "html": FakeResponse(b"<html>", "text/html"),
        "svg": FakeResponse(b"<svg/>", "image/svg+xml"),
        "large": FakeResponse(bytes(images.MAX_REMOTE_IMAGE_BYTES + 1), "image/png"),
    }
    for kind, status in (("html", 415), ("svg", 415), ("large", 413)):
        monkeypatch.setattr(images, "open_url", lambda request, kind=kind: responses[kind])
        assert fetch().status_code == status, kind

    def unreachable(request):
        raise urllib.error.URLError("Name or service not known")

    monkeypatch.setattr(images, "open_url", unreachable)
    failed = fetch()
    assert failed.status_code == 502
    assert "Name or service not known" in failed.json()["detail"]


def test_fetch_image_refuses_redirects_away_from_the_web():
    handler = images._WebOnlyRedirects()
    request = urllib.request.Request("https://shop.example/x")
    with pytest.raises(HTTPException) as raised:
        handler.redirect_request(request, None, 302, "Found", Message(), "file:///etc/passwd")
    assert raised.value.status_code == 422


def test_new_item_can_be_placed_in_several_boxes_at_once(lab):
    unit = lab.unit()
    shelf = lab.shelf()
    first, second = lab.box(shelf["id"]), lab.box(shelf["id"])
    tray = lab.post(f"/boxes/{second['code']}/compartments", {"name": "A"})
    item = lab.item(
        "Widget",
        unit["id"],
        placements=[
            {"box_id": first["id"], "quantity": "40"},
            {"box_id": second["id"], "compartment_id": tray["id"], "quantity": "60"},
            {"box_id": second["id"], "quantity": "0"},
        ],
    )
    assert item["total_quantity"] == "100"
    assert item["placement_count"] == 3

    detail = lab.client.get(f"/api/v1/items/{item['id']}").json()
    assert [(p["box"]["code"], p["quantity"]) for p in detail["placements"]] == [
        (first["code"], "40"),
        (second["code"], "60"),
        (second["code"], "0"),
    ]
    history = lab.client.get(
        f"/api/v1/stock-entries/{detail['placements'][0]['id']}/adjustments"
    ).json()
    assert [(a["amount"], a["note"]) for a in history] == [("40", "Initial stock")]


def test_new_item_is_not_created_when_a_placement_is_rejected(lab):
    unit = lab.unit()
    shelf = lab.shelf()
    box, removed = lab.box(shelf["id"]), lab.box(shelf["id"])
    lab.post(f"/boxes/{removed['code']}/remove", {}, status=200)
    good = {"box_id": box["id"], "quantity": "5"}

    lab.item("Twice", unit["id"], status=422, placements=[good, {**good, "quantity": "1"}])
    lab.item("Gone", unit["id"], status=409, placements=[good, {"box_id": removed["id"]}])
    lab.item("Half", unit["id"], status=422, placements=[{**good, "quantity": "1.5"}])
    lab.item("Nowhere", unit["id"], status=422, placements=[{"box_id": 999999}])

    page = lab.client.get("/api/v1/items").json()
    assert page["total"] == 0
    assert lab.client.get(f"/api/v1/boxes/{box['code']}").json()["contents"] == []
