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
        ".cm-scroller": {
          overflow: "auto",
          fontFamily: "Consolas,monospace",
          fontSize: "14px",
        },
      }),
    ],
  });
  return {
    symbols: () => {
      const doc = view.state.doc,
        list = [];
      cpp()
        .language.parser.parse(doc.toString())
        .iterate({
          enter(n) {
            let label;
            if (n.name === "FunctionDeclarator") {
              let parent = n.node.parent;
              while (parent?.name === "PointerDeclarator")
                parent = parent.parent;
              if (parent?.name === "FunctionDefinition")
                label = n.node.getChild("Identifier");
            } else if (
              n.name === "StructSpecifier" &&
              n.node.getChild("FieldDeclarationList")
            ) {
              label = n.node.getChild("TypeIdentifier");
            }
            if (label)
              list.push({
                name: doc.sliceString(label.from, label.to),
                line: doc.lineAt(label.from).number,
              });
          },
        });
      return list;
    },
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
