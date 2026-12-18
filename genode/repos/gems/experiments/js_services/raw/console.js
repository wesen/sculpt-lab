/* Explicit, local console evaluation only. No native JS callbacks are injected. */
(() => {
  "use strict"
  let collection, pending, result
  const parse = JSON.parse, stringify = JSON.stringify, evaluate = eval
  return (topic, bytes) => {
    if (topic === "state") collection = parse(bytes)
    if (topic === "evaluate") {
      const request = parse(bytes)
      if (!protocol.valid(request) || typeof request.source !== "string") return
      pending = request
    }
    if (!pending || !collection || pending.atRevision > collection.revision) return
    const {generation, seq, source} = pending
    pending = null
    if (generation === result?.generation && seq === result?.seq)
      return ["result", stringify(result), ""]
    result = {generation, seq}
    try {
      globalThis.collection = parse(stringify(collection))
      globalThis.items = globalThis.collection.items
      globalThis.edit = (url, note) => {
        if (!collection.items.some(item => item.url === url) || typeof note !== "string")
          throw Error("Use edit(items[0].url, 'note')")
        result.request = {action: "edit", url, note}
        return "Edit requested"
      }
      const value = evaluate(source)
      result.text = typeof value === "string" ? value : stringify(value) ?? String(value)
    } catch (error) {
      delete result.request
      result.text = String(error)
    }
    let response = stringify(result)
    if (!protocol.fits(response)) {
      result = {generation, seq, text: "Output exceeds the Report buffer"}
      response = stringify(result)
    }
    return ["result", response, "evaluated seq=" + seq]
  }
})()
