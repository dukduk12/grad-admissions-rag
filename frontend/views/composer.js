export default function ({parentElement, data, setTriggerValue}) {
  const input = parentElement.querySelector("textarea");
  const menu = parentElement.querySelector("#menu");
  const send = parentElement.querySelector("#send");
  let matches = [], active = 0;

  function highlight() {
    for (const [i, row] of [...menu.querySelectorAll("button")].entries()) {
      row.setAttribute("aria-selected", String(i === active));
      if (i === active) {
        input.setAttribute("aria-activedescendant", row.id);
        row.scrollIntoView({block: "nearest"});
      }
    }
  }

  function fill(text) {
    input.value = text;
    input.focus();
    input.setSelectionRange(text.length, text.length);
    refresh();
  }

  function refresh() {
    input.style.height = "auto";
    input.style.height = input.scrollHeight + "px";
    const q = input.value.trimStart();
    menu.hidden = !q.startsWith("/");
    send.disabled = !q || !menu.hidden;
    input.removeAttribute("aria-activedescendant");
    menu.replaceChildren();
    if (menu.hidden) return;
    const filter = q.slice(1).trim().toLowerCase();
    matches = data.filter(pair => pair.join(" ").toLowerCase().includes(filter));
    active = 0;
    const hint = document.createElement("small");
    hint.textContent = matches.length ? "예시 질문   ·   ↑ ↓ 이동   ·   Enter 선택 후 수정   ·   Esc 닫기"
                                      : "일치하는 예시가 없습니다. Esc로 닫기";
    menu.append(hint);
    matches.forEach(([label, question], i) => {
      const row = document.createElement("button");
      row.id = "sample-" + i;
      row.setAttribute("role", "option");
      const title = document.createElement("b");
      title.textContent = label;
      row.append(title, document.createTextNode(question));
      row.onclick = () => fill(question);
      menu.append(row);
    });
    highlight();
  }

  function submit() {
    if (send.disabled) return;
    send.disabled = true;
    setTriggerValue("submit", input.value.trim());
    input.value = "";
  }

  input.oninput = refresh;
  send.onclick = submit;
  input.onkeydown = e => {
    if (e.isComposing || e.keyCode === 229) return;
    if (!menu.hidden && ["ArrowUp", "ArrowDown", "Escape", "Enter"].includes(e.key)) {
      e.preventDefault();
      if (e.key === "Escape") return fill("");
      if (!matches.length) return;
      if (e.key === "Enter") return fill(matches[active][1]);
      active = (active + (e.key === "ArrowDown" ? 1 : -1) + matches.length) % matches.length;
      highlight();
    } else if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      if (!e.repeat) submit();
    }
  };
  refresh();
}
