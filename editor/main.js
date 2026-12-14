import { basicSetup, EditorView } from "codemirror";
import { cpp } from "@codemirror/lang-cpp";
import { gotoLine, openSearchPanel } from "@codemirror/search";
window.openCode = (parent, doc, onchange) => {
  const view = new EditorView({
    parent,
    doc,
    extensions: [
      basicSetup,
      cpp(),
      EditorView.updateListener.of((u) => {
        if (u.docChanged) onchange();
      }),
      EditorView.theme({
        "&": { height: "100%" },
        ".cm-scroller": { overflow: "auto", fontFamily: "Consolas,monospace", fontSize: "14px" },
      }),
    ],
  });
  return {
    destroy: () => view.destroy(),
    value: () => view.state.doc.toString(),
    search: () => openSearchPanel(view),
    go: () => gotoLine(view),
    jump: (n) => {
      const pos = view.state.doc.line(n).from;
      view.dispatch({ selection: { anchor: pos }, scrollIntoView: true });
      view.focus();
    },
  };
};
