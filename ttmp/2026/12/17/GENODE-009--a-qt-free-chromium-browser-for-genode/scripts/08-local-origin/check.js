const button = document.querySelector("#ping")
const result = document.querySelector("#result")
const number = document.querySelector("#number")
document.querySelector("#binding").value = typeof globalThis.genode
button.disabled = false
button.addEventListener("click", async () => {
  button.disabled = true
  result.textContent = "Waiting for reply"
  try {
    const response = await fetch("/ping", {cache: "no-store", credentials: "omit"})
    const body = await response.text()
    if (!response.ok || !/^\d+$/.test(body)) throw new Error("Invalid reply")
    number.value = body
    result.textContent = "Server reply"
    result.parentElement.classList.remove("failed")
  } catch {
    result.textContent = "Request failed"
    result.parentElement.classList.add("failed")
  } finally {
    button.disabled = false
  }
})
