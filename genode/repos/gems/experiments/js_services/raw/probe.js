/* Synthetic editor for the service-only Sculpt deployment. No network or Gui. */
(() => {
  "use strict"
  const generation = "guest-fixture"
  const title = "V8 & Sculpt <field guide> π"
  const url = "https://example.org/reference?a=7&b=9"
  const note = "Desk “one”\n<note> & 'two' λ"
  const submit = value => ["request", JSON.stringify({generation, ...value}), "submit " + value.action]
  const inspect = (seq, source) => ["evaluate",
    JSON.stringify({generation, seq, source, atRevision: 1}), "evaluate " + seq]
  const log = message => ["", "", message]
  let stage = "startup", state, notice, sampled = ""
  function check(value, label) {
    if (!value) throw Error("probe failed " + label)
  }
  function verify() {
    const item = state.items[0]
    check(state.revision === 2 && state.items.length === 1 && item.url === url &&
          item.title === title && item.note === note && state.ack.seq === 2, "saved record")
  }
  return (topic, bytes) => {
    const message = JSON.parse(bytes)
    if (topic === "metrics") {
      const members = message.children.filter(x => x.name !== "js_bus")
      const status = members.map(x => x.name + " v" + x.version + " " + x.status).join(" ")
      if (sampled === status) return
      sampled = status
      return log("resources " + members.map(x => x.name + ":" + x.version + ":" + x.status +
        ":" + x.ram + "/" + x.ramAssigned + ":" + x.caps + "/" + x.capsAssigned).join(" "))
    }
    if (topic === "notice") notice = message
    if (topic === "state") {
      state = message
      if (stage === "startup") {
        if (state.revision === 0) {
          check(state.items.length === 0, "initial")
          stage = "save"
          return submit({seq: 1, action: "save", title, url})
        }
        verify()
        stage = "restored"
        return log("PASS restored revision=2 title and note exact")
      }
      if (stage === "save" && state.ack?.seq === 1) {
        check(state.items[0].title === title && state.revision === 1, "title")
        stage = "replay"
        return submit({seq: 1, action: "save", title, url})
      }
      if (stage === "replay") {
        check(state.items.length === 1 && state.revision === 1, "replay")
        stage = "inspect"
        return inspect(1, "globalThis.remember = items[0].title")
      }
      if (stage === "edit" && state.ack?.seq === 2) {
        verify()
        stage = "committed"
      }
      if (stage === "done" || stage === "restored") {
        verify()
        return log("PASS retained revision=2 across publisher replacement")
      }
    }
    if (topic === "result" && message.generation === generation) {
      if (stage === "inspect" && message.seq === 1) {
        check(message.text === title, "console read")
        stage = "stateful"
        return inspect(2, "remember + ':' + (typeof fetch) + ':' + (typeof require)")
      }
      if (stage === "stateful" && message.seq === 2) {
        check(message.text === title + ":undefined:undefined", "console realm")
        stage = "proposal"
        return inspect(3, "edit(items[0].url," + JSON.stringify(note) + ")")
      }
      if (stage === "proposal" && message.seq === 3) {
        check(message.request?.note === note && message.request.url === url, "proposal")
        stage = "edit"
        return submit({...message.request, seq: 2})
      }
    }
    if (stage === "committed" && notice?.revision === 2) {
      stage = "done"
      return log("PASS save replay console isolation edit exact Unicode notification revision=2")
    }
    if (topic === "notice" && (stage === "done" || stage === "restored")) {
      check(notice.revision === 2, "observer restart")
      return log("PASS observer initial revision=2 " + notice.text)
    }
  }
})()
