(() => {
  "use strict"
  return (topic, bytes) => {
    const children = JSON.parse(bytes).map(([name, version, ram, ramAssigned, caps, capsAssigned, status]) =>
      ({name, version, ram, ramAssigned, caps, capsAssigned, status}))
    return ["metrics", JSON.stringify({children}), ""]
  }
})()
