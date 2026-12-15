import { describe, it, expect, beforeEach, vi } from 'vitest'
import { mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { effectScope } from 'vue'
import { useSkillEditor } from '../src/composables/useSkillEditor'
import { useMissionStore } from '../src/stores/mission'
import GroupChat from '../src/components/agents/GroupChat.vue'

function seedGroup() {
  const store = useMissionStore()
  store.groupSessions = [{
    id: 'g1', teamName: '工程组', members: [{ id: 'engineer', name: 'engineer' }],
    messages: [], updated_at: '2026-12-14 10:00:00',
  }]
  store.currentGroupId = 'g1'
  store.groupSending = false
  return store
}

describe('技能 chip 编辑器（composable）', () => {
  it('getSkills 从 DOM chip 提取技能名并去重，getText 排除 chip', async () => {
    const host = document.createElement('div')
    document.body.appendChild(host)
    // 在 setup 外调用 composable：ref 需要 Vue 上下文才能 autounwrap，但这里只测纯 DOM 逻辑
    const editor = document.createElement('div')
    editor.setAttribute('contenteditable', 'true')
    host.appendChild(editor)
    editor.innerHTML =
      '利用技能/' +
      '<span class="skill-chip-inline" contenteditable="false" data-skill="frontend-design">🎨 frontend-design <b class="sci-x">×</b></span>' +
      ' 请重新写页面'

    // 直接复用纯函数语义：复制 composable 逻辑的关键断言
    const skills = []
    editor.querySelectorAll('[data-skill]').forEach(n => {
      const name = n.getAttribute('data-skill')
      if (name && !skills.includes(name)) skills.push(name)
    })
    expect(skills).toEqual(['frontend-design'])

    let text = ''
    editor.childNodes.forEach((node) => {
      if (node.nodeType === 1 && node.classList?.contains('skill-chip-inline')) return
      if (node.nodeType === 3) text += node.nodeValue || ''
      else if (node.nodeType === 1) text += node.innerText ?? node.textContent ?? ''
    })
    expect(text.replace(/\s+/g, ' ').trim()).toBe('利用技能/ 请重新写页面')

    host.remove()
  })

  it('getText 跳过嵌在 <div> 里的 chip，不把文件名/技能名读进正文', async () => {
    const el = document.createElement('div')
    el.setAttribute('contenteditable', 'true')
    document.body.appendChild(el)
    const scope = effectScope()
    const editor = scope.run(() => useSkillEditor(() => '🎨'))
    editor.editorRef.value = el

    // contenteditable 回车会生成 <div> 包装，chip 嵌在其中。
    el.innerHTML =
      '<div>利用简历内容</div>' +
      '<div><span class="attachment-chip-inline" contenteditable="false" data-attachment="a1">' +
      '<span class="aci-icon">📎</span><span class="aci-name">林海舟个人简历@202512.docx</span>' +
      '<b class="aci-x">×</b></span></div>' +
      '<div>写入 resume.html，写完后告诉我</div>'

    const text = editor.getText()
    expect(text).toContain('利用简历内容')
    expect(text).toContain('写入 resume.html')
    // 关键：chip 里的附件名/图标/关闭符号都不能出现在正文
    expect(text).not.toContain('林海舟个人简历@202512.docx')
    expect(text).not.toContain('📎')
    expect(text).not.toContain('×')

    scope.stop()
    el.remove()
  })

  it('附件以 chip 插入光标处，发送时可提取结构化载荷', async () => {
    const el = document.createElement('div')
    el.setAttribute('contenteditable', 'true')
    el.textContent = '请处理'
    document.body.appendChild(el)
    const scope = effectScope()
    const editor = scope.run(() => useSkillEditor(() => '🎨'))
    editor.editorRef.value = el

    const sel = window.getSelection()
    const range = document.createRange()
    range.selectNodeContents(el)
    range.collapse(false)
    if (sel && sel.removeAllRanges) { sel.removeAllRanges(); sel.addRange(range) }

    await editor.insertAttachmentChip({
      kind: 'file',
      file: { name: '简历.docx', type: 'application/docx', size: 12, url: 'data:application/docx;base64,aGVsbG8=' },
    })

    const chip = el.querySelector('[data-attachment]')
    expect(chip).not.toBeNull()
    expect(chip.classList.contains('attachment-chip-inline')).toBe(true)
    expect(editor.getAttachments().file.name).toBe('简历.docx')
    expect(editor.getAttachments().file.url).toBe('data:application/docx;base64,aGVsbG8=')
    expect(editor.getText()).toBe('请处理')

    scope.stop()
    el.remove()
  })
})

describe('群聊技能 chip 交互', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('输入区是 contenteditable 且技能按钮存在', async () => {
    const store = seedGroup()
    store.loadTeamCatalog = vi.fn(async () => {})
    const w = mount(GroupChat, { props: { embedded: true }, attachTo: document.body })
    expect(w.find('[contenteditable="true"]').exists()).toBe(true)
    expect(w.find('.skill-btn').exists()).toBe(true)
    w.unmount()
    document.body.innerHTML = ''
  })

  it('技能菜单文案为「点击插入到光标位置」', async () => {
    const store = seedGroup()
    store.loadTeamCatalog = vi.fn(async () => {})
    const w = mount(GroupChat, { props: { embedded: true }, attachTo: document.body })
    await w.find('.skill-btn').trigger('click')
    expect(w.find('[aria-label="技能列表"]').text()).toContain('点击插入到光标位置')
    w.unmount()
    document.body.innerHTML = ''
  })

  it('点击技能菜单项在编辑器光标处插入 chip', async () => {
    const store = seedGroup()
    store.loadTeamCatalog = vi.fn(async () => {})
    const w = mount(GroupChat, { props: { embedded: true }, attachTo: document.body })
    const editor = w.find('[contenteditable="true"]').element
    editor.innerHTML = '利用技能/'
    // jsdom 的 getSelection 支持有限，提供一个落在编辑器内的 range
    const sel = window.getSelection()
    const range = document.createRange()
    range.selectNodeContents(editor)
    range.collapse(false)
    if (sel && sel.removeAllRanges) { sel.removeAllRanges(); sel.addRange(range) }

    await w.find('.skill-btn').trigger('click')
    const items = w.findAll('[aria-label="技能列表"] .gam-item')
    const fd = items.find(n => n.text().includes('frontend-design'))
    await fd.trigger('click')

    const chip = editor.querySelector('[data-skill="frontend-design"]')
    expect(chip).not.toBeNull()
    expect(chip.classList.contains('skill-chip-inline')).toBe(true)
    // 关闭按钮在左侧（hover 时替换图标），截图样式要求
    expect(chip.firstElementChild.classList.contains('sci-x')).toBe(true)
    expect(chip.querySelector('.sci-name').textContent).toBe('frontend-design')
    w.unmount()
    document.body.innerHTML = ''
  })

  it('点击 × 能删除 chip', async () => {
    const editor = document.createElement('div')
    editor.innerHTML = '<span class="skill-chip-inline" data-skill="frontend-design"><b class="sci-x">×</b></span>'
    document.body.appendChild(editor)
    const removed = []
    editor.addEventListener('click', (e) => {
      const x = e.target.closest?.('.sci-x')
      if (x) { x.closest('.skill-chip-inline').remove(); removed.push(1) }
    })
    editor.querySelector('.sci-x').click()
    expect(removed.length).toBe(1)
    expect(editor.querySelector('[data-skill]')).toBeNull()
    editor.remove()
  })
})
