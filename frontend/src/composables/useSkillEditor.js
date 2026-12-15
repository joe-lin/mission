import { ref, nextTick } from 'vue'

/**
 * 富文本技能输入编辑器（workbuddy 同款 chip）。
 *
 * 在 contenteditable 输入区里，把选中的技能作为不可编辑 chip 插入到光标位置：
 *   <span class="skill-chip-inline" contenteditable="false" data-skill="frontend-design">
 *     <b class="sci-x">×</b> 🎨 frontend-design
 *   </span>
 * 关闭按钮在左侧（默认隐藏，hover 时替换图标显示）。
 * 发送时从 DOM 读取纯文本（含技能名，便于后端 detect_requested_skills 识别）
 * 与结构化 skills 列表（供 body.skill 精确传递）。
 *
 * 两个聊天组件（AgentChat / GroupChat）共用，保证交互一致。
 */
export function useSkillEditor(skillIcon) {
  const editorRef = ref(null)
  const isComposing = ref(false)
  // 附件 payload（含 data URL）不写进 DOM 属性，避免超长 HTML；
  // DOM 里只放 id，提交时再查回结构化数据。
  const attachmentPayloads = new Map()

  // 判断节点是否为技能/附件 chip。
  function isChip(node) {
    return node?.nodeType === 1 && (
      node.classList?.contains('skill-chip-inline') ||
      node.classList?.contains('attachment-chip-inline')
    )
  }

  // 读取编辑器纯文本：递归跳过整棵 chip 子树。
  // 旧实现只检查顶层 childNodes；contenteditable 回车会生成 <div>/<p> 包装节点，
  // chip 嵌在其中时其 innerText（文件名/技能名）会被误读进正文，导致发送后
  // 用户气泡里出现 chip 的纯文本，与编辑窗口显示不一致。
  function getText() {
    const el = editorRef.value
    if (!el) return ''
    let text = ''
    function walk(node) {
      if (isChip(node)) return  // 整棵子树跳过，不读 chip 内任何文本
      if (node.nodeType === 3) { text += node.nodeValue || ''; return }
      if (node.nodeType !== 1) return
      const tag = String(node.tagName || '').toLowerCase()
      // contenteditable 的换行约定：<br> 与块级元素的收尾各补一个换行。
      if (tag === 'br') { text += '\n'; return }
      node.childNodes.forEach(walk)
      if (tag === 'div' || tag === 'p') text += '\n'
    }
    el.childNodes.forEach(walk)
    return text.replace(/\u00a0/g, ' ').trimEnd()
  }

  // 用纯文本整体替换编辑器内容，同时保留已有 chip（追加到末尾）。
  // 供 @ 提及等"直接改 draft"的操作写回 DOM。
  function setText(text) {
    const el = editorRef.value
    if (!el) return
    const chips = Array.from(el.querySelectorAll?.('.skill-chip-inline, .attachment-chip-inline') || [])
    el.textContent = text || ''
    chips.forEach((c) => el.appendChild(c))
  }

  // 读取所有 chip 里的技能名（结构化，按出现顺序，去重）
  function getSkills() {
    const el = editorRef.value
    if (!el) return []
    const out = []
    el.querySelectorAll?.('[data-skill]').forEach((node) => {
      const name = node.getAttribute('data-skill')
      if (name && !out.includes(name)) out.push(name)
    })
    return out
  }

  // 在光标处插入技能 chip；光标不在编辑器内则追加到末尾。
  async function insertChip(id) {
    const el = editorRef.value
    if (!el || !id) return
    el.focus()
    await nextTick()
    const sel = window.getSelection?.()
    let range = sel && sel.rangeCount ? sel.getRangeAt(0) : null
    if (!range || !el.contains(range.commonAncestorContainer)) {
      range = document.createRange()
      range.selectNodeContents(el)
      range.collapse(false) // 末尾
    } else {
      range.deleteContents()
    }

    const chip = document.createElement('span')
    chip.className = 'skill-chip-inline'
    chip.setAttribute('contenteditable', 'false')
    chip.setAttribute('data-skill', id)
    chip.innerHTML =
      `<b class="sci-x" title="移除技能">×</b>` +
      `<span class="sci-icon">${skillIcon(id)}</span>` +
      `<span class="sci-name">${id}</span>`

    range.insertNode(chip)
    // 光标移到 chip 之后，方便继续输入
    const after = document.createRange()
    after.setStartAfter(chip)
    after.collapse(true)
    if (sel) { sel.removeAllRanges(); sel.addRange(after) }
  }

  // 读取附件 chip（同类型取最后一个）：{ image, file }
  function getAttachments() {
    const el = editorRef.value
    const out = { image: '', file: null }
    el?.querySelectorAll?.('[data-attachment]').forEach((node) => {
      const payload = attachmentPayloads.get(node.getAttribute('data-attachment'))
      if (!payload) return
      if (payload.kind === 'image') out.image = payload.url
      else out.file = payload.file
    })
    return out
  }

  // 在光标处插入附件 chip，交互与技能 chip 完全一致。
  async function insertAttachmentChip(payload) {
    const el = editorRef.value
    if (!el || !payload) return
    const kind = payload.kind === 'image' ? 'image' : 'file'
    const id = `att-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    // 同类附件只保留一个，避免与单附件 payload 契约冲突。
    el.querySelectorAll?.(`[data-attachment-kind="${kind}"]`).forEach((node) => {
      attachmentPayloads.delete(node.getAttribute('data-attachment'))
      node.remove()
    })
    attachmentPayloads.set(id, {
      kind,
      url: kind === 'image' ? (payload.url || '') : '',
      file: kind === 'file' ? (payload.file || null) : null,
    })

    el.focus()
    await nextTick()
    const sel = window.getSelection?.()
    let range = sel && sel.rangeCount ? sel.getRangeAt(0) : null
    if (!range || !el.contains(range.commonAncestorContainer)) {
      range = document.createRange()
      range.selectNodeContents(el)
      range.collapse(false)
    } else {
      range.deleteContents()
    }

    const chip = document.createElement('span')
    chip.className = 'attachment-chip-inline'
    chip.setAttribute('contenteditable', 'false')
    chip.setAttribute('data-attachment', id)
    chip.setAttribute('data-attachment-kind', kind)
    const icon = document.createElement('span')
    icon.className = 'aci-icon'
    if (kind === 'image' && payload.url) {
      const img = document.createElement('img')
      img.src = payload.url
      img.alt = ''
      icon.appendChild(img)
    } else {
      icon.textContent = '📎'
    }
    const name = document.createElement('span')
    name.className = 'aci-name'
    name.textContent = kind === 'image'
      ? '图片'
      : String(payload.file?.name || '附件')
    const x = document.createElement('b')
    x.className = 'aci-x'
    x.title = '移除附件'
    x.textContent = '×'
    chip.append(icon, name, x)

    range.insertNode(chip)
    const after = document.createRange()
    after.setStartAfter(chip)
    after.collapse(true)
    if (sel) { sel.removeAllRanges(); sel.addRange(after) }
  }

  // 点击 × 删除 chip（事件委托入口）
  function onEditorClick(e) {
    const target = e.target
    if (!target) return
    const skillX = target.closest?.('.sci-x')
    if (skillX) {
      const chip = skillX.closest?.('.skill-chip-inline')
      if (chip) { e.preventDefault?.(); chip.remove() }
      return
    }
    const attachX = target.closest?.('.aci-x')
    if (attachX) {
      const chip = attachX.closest?.('.attachment-chip-inline')
      if (chip) {
        e.preventDefault?.()
        attachmentPayloads.delete(chip.getAttribute('data-attachment'))
        chip.remove()
      }
    }
  }

  // 清空编辑器内容（发送后调用）
  function clear() {
    const el = editorRef.value
    if (el) el.innerHTML = ''
    attachmentPayloads.clear()
  }

  // 同步 draft（用于字数统计）：返回当前文本
  function onInput() {
    return getText()
  }

  // 在 contenteditable 上设置光标到末尾（移除 @ 等之后）
  async function focusEnd() {
    const el = editorRef.value
    if (!el) return
    el.focus()
    await nextTick()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    const sel = window.getSelection?.()
    if (sel) { sel.removeAllRanges(); sel.addRange(range) }
  }

  return {
    editorRef, isComposing,
    getText, getSkills, insertChip, getAttachments, insertAttachmentChip,
    onEditorClick, clear, onInput, focusEnd, setText,
  }
}
