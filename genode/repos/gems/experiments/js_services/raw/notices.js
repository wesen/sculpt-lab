(() => {
  "use strict"
  let previous
  return (topic, bytes) => {
    const current = JSON.parse(bytes)
    const {revision, items} = current
    if (revision === previous?.revision) return
    const text = !previous ? (items.length ? "Collection restored" : "Ready to save") :
      items.length > previous.items.length ? "Saved to collection" :
      items.length < previous.items.length ? "Item removed" : "Note updated"
    previous = current
    return ["notice", JSON.stringify({revision, text}), "notice revision=" + revision + " " + text]
  }
})()
