import { useMemo } from 'react'
import CodeMirror, { EditorView } from '@uiw/react-codemirror'
import { python } from '@codemirror/lang-python'
import { cpp } from '@codemirror/lang-cpp'
import { java } from '@codemirror/lang-java'
import { indentUnit } from '@codemirror/language'
import { indentWithTab } from '@codemirror/commands'
import { keymap } from '@codemirror/view'
import { createTheme } from '@uiw/codemirror-themes'
import { tags as t } from '@lezer/highlight'

// One language extension per app language. C and C++ share the same
// CodeMirror grammar (there's no separate "C" package) - close enough for
// syntax highlighting/indentation, which don't meaningfully differ between
// the two for this purpose.
const LANGUAGE_EXTENSION = {
  Python: python,
  C: cpp,
  'C++': cpp,
  Java: java,
}

// Dark editor theme independent of the app's own (currently inverted)
// --panel / --panel-raised variables, so the editor reads correctly as
// "code" regardless of what the surrounding page looks like.
const editorTheme = createTheme({
  theme: 'dark',
  settings: {
    background: '#1a2029',
    foreground: '#e7ebf1',
    caret: '#e8a33d',
    selection: '#33465c',
    selectionMatch: '#2a3a4c',
    lineHighlight: '#222a36',
    gutterBackground: '#161b23',
    gutterForeground: '#5c6472',
    gutterBorder: '#2a303c',
  },
  styles: [
    { tag: t.comment, color: '#6a7383' },
    { tag: t.keyword, color: '#e8a33d' },
    { tag: [t.string, t.special(t.string)], color: '#6fcf7f' },
    { tag: t.number, color: '#4fd1c5' },
    { tag: [t.definition(t.variableName), t.function(t.variableName)], color: '#7cb7ff' },
    { tag: t.typeName, color: '#4fd1c5' },
    { tag: t.operator, color: '#e7ebf1' },
  ],
})

/**
 * LeetCode-style code editor: syntax highlighting + language-aware
 * auto-indent (indents after `:`/`{`, keeps indentation on Enter, matches
 * brackets) for whichever of Python / C / C++ / Java is active.
 *
 * When `locked` is true, copy/cut/paste are blocked at the DOM level
 * (same intent as the old textarea's onCopy/onCut/onPaste handlers) and
 * `onBlockedAction` fires so the caller can show its own warning message.
 */
export default function CodeEditor({ language, value, onChange, locked, onBlockedAction }) {
  const extensions = useMemo(() => {
    const langExt = (LANGUAGE_EXTENSION[language] || LANGUAGE_EXTENSION.Python)()
    const ext = [langExt, indentUnit.of('    '), keymap.of([indentWithTab])]
    if (locked) {
      ext.push(
        EditorView.domEventHandlers({
          copy(e) {
            e.preventDefault()
            onBlockedAction?.()
          },
          cut(e) {
            e.preventDefault()
            onBlockedAction?.()
          },
          paste(e) {
            e.preventDefault()
            onBlockedAction?.()
          },
        })
      )
    }
    return ext
  }, [language, locked, onBlockedAction])

  return (
    <CodeMirror
      value={value}
      height="360px"
      theme={editorTheme}
      extensions={extensions}
      onChange={onChange}
      basicSetup={{
        indentOnInput: true,
        autocompletion: false,
        foldGutter: true,
        highlightActiveLine: true,
        highlightActiveLineGutter: true,
      }}
      style={{ fontFamily: 'var(--font-mono)', fontSize: 13, borderRadius: 8, overflow: 'hidden' }}
    />
  )
}
