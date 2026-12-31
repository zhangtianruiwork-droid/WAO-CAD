// This button deliberately has no workbench action attribute. Changing language
// reloads the current URL and must never save or discard someone's draft.
(() => {
  const english = document.documentElement.lang === 'en'
  const header = document.querySelector('header')
  const button = document.createElement('button')
  button.type = 'button'
  button.id = 'wao-language'
  button.lang = english ? 'zh-CN' : 'en'
  button.title = english ? 'Switch to Simplified Chinese' : 'Switch to English'
  button.innerHTML = '<svg aria-hidden="true" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19M12 2.5c5.2 4.7 5.2 14.3 0 19-5.2-4.7-5.2-14.3 0-19Z"/></svg>'
  button.append(english ? '中文' : 'English')
  const grow = header.querySelector('.grow')
  if (grow) grow.after(button)
  else header.append(button)

  function canReload() {
    if (window.waoUnsaved?.() || document.querySelector('dialog[open], #busy:not([hidden]), body.busy')) {
      alert(english ? 'Please finish the current operation and save pending changes before switching languages.'
        : '请先完成当前操作并保存修改，再切换语言。')
      return false
    }
    return true
  }
  button.onclick = async event => {
    event.stopPropagation()
    if (!canReload()) return
    button.disabled = true
    try {
      const language = english ? 'zh' : 'en'
      const response = await fetch('/ui-language', {
        method: 'POST', headers: {'X-WAO':'workbench', 'X-WAO-Language':language}
      })
      if (!response.ok || (await response.json()).language !== language) throw Error()
      if (!canReload()) return
      const next = new URL(location.href)
      next.searchParams.delete('lang')
      location.replace(next.href)
    } catch {
      alert(english ? 'Unable to save language. Check that the WAO CAD folder is writable.'
        : '无法保存语言设置，请确认 WAO CAD 数据目录可写。')
    } finally {
      button.disabled = false
    }
  }
})()
