/* The only writer is panel -> request. Exactly one outstanding edit. */
(() => {
  "use strict"
  let state
  const badItem = "Check the action and item"
  function fits(items) {
    // Even after a short generation, a later editor may need a full-width ack.
    return protocol.fits(JSON.stringify({
      revision: Number.MAX_SAFE_INTEGER,
      ack: {generation: protocol.maxGeneration, seq: Number.MAX_SAFE_INTEGER, error: badItem},
      items
    }))
  }
  function validItem(item) {
    return item && typeof item.url === "string" && /^https?:\/\/[^\s]+$/i.test(item.url) &&
      typeof item.title === "string" && typeof item.note === "string"
  }
  function output(event) {
    return ["state", JSON.stringify(state), event + " revision=" + state.revision +
      " items=" + state.items.length]
  }
  return (topic, bytes) => {
    if (topic === "restore") {
      state = JSON.parse(bytes) ?? {revision: 0, ack: null, items: []}
      if (!Number.isSafeInteger(state.revision) || !Array.isArray(state.items) ||
          !state.items.every(validItem) || !fits(state.items) ||
          (state.ack !== null && !protocol.valid(state.ack))) throw Error("Invalid collection file")
      return output("restore")
    }
    const command = JSON.parse(bytes)
    if (!protocol.valid(command)) return
    const {generation, seq, action, url, title, note = ""} = command
    if (generation === state.ack?.generation && seq <= state.ack.seq) return output("replay")
    const items = state.items.slice()
    const index = items.findIndex(item => item.url === url)
    let error = ""
    if (action === "save" && validItem({title, url, note})) {
      if (index === -1) items.push({url, title, note})
    } else if (action === "edit" && index !== -1 && typeof note === "string") {
      items[index] = {...items[index], note}
    } else if (action === "remove" && index !== -1) {
      items.splice(index, 1)
    } else error = badItem
    const changed = JSON.stringify(items) !== JSON.stringify(state.items)
    const candidate = {revision: state.revision + Number(changed), ack: {generation, seq}, items}
    if (!fits(items)) error = "Collection full"
    state = error ? {...state, ack: {generation, seq, error}} : candidate
    return output(error || action)
  }
})()
