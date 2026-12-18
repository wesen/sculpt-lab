// Page-local form bindings for the two trusted counter documents.
// Rendered strings come from this state after the original script runs.
const window = globalThis;
let focused, resizeListener;
window.addEventListener = (name, callback) => {
    if (name === "resize") resizeListener = callback;
};
const field = {
    value: initialAmount,
    get valueAsNumber() { return this.value === "" ? NaN : Number(this.value); },
    focus() { focused = this; }
};
const controls = {
    input: field,
    form: {},
    "#size": {},
    "#events": {},
    "#count": { value: initialOutput }
};
const document = {
    querySelector(selector) { return controls[selector] ?? null; }
};

function activate(key) {
    if (key === "button" || (key === "enter" && focused === field)) {
        if (Number.isInteger(field.valueAsNumber)) {
            const event = { defaultPrevented: false,
                            preventDefault() { this.defaultPrevented = true; } };
            controls.form.onsubmit(event);
            if (!event.defaultPrevented) throw Error("Unexpected navigation");
        }
    } else if (focused === field) {
        if (key === "backspace") field.value = field.value.slice(0, -1);
        if (/^[0-9]$/.test(key)) field.value += key;
    }
}
function displayed() {
    return [controls["#size"].textContent, controls["#count"].value,
            field.value, controls["#events"].textContent];
}
