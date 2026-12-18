// Exercise the exact page programs before QEMU. This is a host unit test.
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";
const read = (name) => fs.readFileSync(name, "utf8");
const program = (html) => html.split("<script>")[1].split("</script>")[0];
const original = program(read("repos/gems/experiments/html_window/raw/index.html"));
const common = "depot/lab/raw/native_html/local";
const states = [];
for (const [role, start, step] of [["alpha",41,1],["beta",100,10]]) {
    const root = "depot/lab/raw/native_" + role + "/local";
    const page = read(root + "/index.html");
    assert.equal(read(root + "/role"), role);
    assert.equal(program(page), original);
    const context = vm.createContext({
        innerWidth:464, innerHeight:480,
        initialAmount:page.match(/type="number" value="(\d+)"/)[1],
        initialOutput:page.match(/id="count">(\d+)/)[1]
    });
    vm.runInContext(read(common + "/host.js"), context);
    vm.runInContext(program(page), context);
    const fields = () => Array.from(context.displayed());
    assert.deepEqual(fields(),["464 × 480",String(start),String(step),"Ready"]);
    context.activate("enter");
    assert.deepEqual(fields(),["464 × 480",String(start+step),String(step),"Input received"]);
    states.push(context);
    console.log(role, fields());
}
const [alpha,beta] = states;
alpha.activate("backspace");
alpha.activate("enter");
assert.equal(alpha.displayed()[1],"42");
alpha.activate("7");
alpha.activate("button");
assert.equal(alpha.displayed()[1],"49");
assert.equal(beta.displayed()[1],"110");
console.log("Edited amount, empty field, button activation and independent state passed.");
