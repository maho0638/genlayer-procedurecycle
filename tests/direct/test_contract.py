import json

def test_cycle_and_immutable(direct_vm, direct_deploy):
    direct_vm.check_pickling = True
    direct_vm.mock_llm("Extract only explicitly required", json.dumps(
        {"complete": True, "edges": [["a", "b"], ["b", "a"]]}))
    c = direct_deploy("contracts/procedure_cycle.py")
    from genlayer import Address
    sender = Address(direct_vm.sender)
    steps = json.dumps([{"id":"a","text":"A waits for B"},
                        {"id":"b","text":"B waits for A"}])
    c.analyze("case", steps)
    receipt = json.loads(c.get_receipt(sender, "case"))
    assert receipt["analysis"]["status"] == "CYCLE"
    assert receipt["analysis"]["cycle"][0] == receipt["analysis"]["cycle"][-1]
    with direct_vm.expect_revert("Receipt already exists"):
        c.analyze("case", steps)

def test_bad_model_output_is_review(direct_vm, direct_deploy):
    direct_vm.mock_llm("Extract only explicitly required", "{}")
    c = direct_deploy("contracts/procedure_cycle.py")
    from genlayer import Address
    sender = Address(direct_vm.sender)
    c.analyze("bad", json.dumps([{"id":"a","text":"A"},{"id":"b","text":"B"}]))
    assert json.loads(c.get_receipt(sender, "bad"))["analysis"]["status"] == "REVIEW"


def test_validator_rejects_different_edges(direct_vm, direct_deploy):
    direct_vm.mock_llm("Extract only explicitly required", json.dumps(
        {"complete": True, "edges": [["a", "b"]]}))
    c = direct_deploy("contracts/procedure_cycle.py")
    c.analyze("case", json.dumps([{"id":"a","text":"A before B"},{"id":"b","text":"B"}]))
    direct_vm.clear_mocks()
    direct_vm.mock_llm("Extract only explicitly required", json.dumps(
        {"complete": True, "edges": [["b", "a"]]}))
    assert direct_vm.run_validator() is False
