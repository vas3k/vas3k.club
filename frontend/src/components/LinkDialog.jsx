import { useLayoutEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { markdownSelection } from "../lib/markdown-selection";

const colors = [
    ["", "Основной"], ["button-inverted", "Инверсный"], ["button-blue", "Синий"], ["button-red", "Красный"],
];
const sizes = [["button-small", "S"], ["", "M"], ["button-big", "L"]];

function ButtonOptions({ title, name, options, value, onChange }) {
    return (
        <fieldset className="markdown-button-options">
            <legend>{title}</legend>
            {options.map(([style, label]) => (
                <label key={style} title={label}>
                    <input type="radio" name={name} aria-label={label} checked={value === style}
                           onChange={() => onChange(style)} />
                    {name === "color" ? <span className={"button " + style} /> : label}
                </label>
            ))}
        </fieldset>
    );
}

function LinkDialog({ input, cm, mode, onClose }) {
    const isButton = mode === "button";
    const title = isButton ? "Вставить кнопку" : "Вставить ссылку";
    const [color, setColor] = useState("");
    const [size, setSize] = useState("");
    const [text, setText] = useState(() => markdownSelection(input, cm).text.replace(/\n/g, " "));
    const classes = ["button", color, size].filter(Boolean);
    const dialog = useRef(null);
    useLayoutEffect(() => dialog.current.showModal(), []);

    function insert(event) {
        event.preventDefault();
        const label = text.trim().replace(/[\[\]]/g, "\\$&");
        const href = event.currentTarget.elements.href.value.trim().replaceAll(" ", "%20").replace(/[()]/g, "\\$&");
        const prefix = isButton ? "." + classes.join(".") + " " : "";
        const markdown = "[" + prefix + label + "](" + href + ")";
        dialog.current.close();
        // Completing an image upload can move the selection while the dialog is open.
        markdownSelection(input, cm).replace(markdown, label ? markdown.length : 1 + prefix.length);
    }

    return (
        <dialog ref={dialog} className="markdown-link-dialog" aria-label={title} onClose={onClose}>
            <form onSubmit={insert}>
                <strong>{title}</strong>
                <label>
                    Адрес
                    <input name="href" type="url" required placeholder="https://" />
                </label>
                <label>
                    {isButton ? "Текст кнопки" : "Текст ссылки"}
                    <input name="label" type="text" value={text} onChange={event => setText(event.target.value)} />
                </label>
                {isButton && (
                    <>
                        <ButtonOptions title="Цвет" name="color" options={colors} value={color} onChange={setColor} />
                        <ButtonOptions title="Размер" name="size" options={sizes} value={size} onChange={setSize} />
                        <div className="markdown-button-preview" aria-hidden="true">
                            <span className={classes.join(" ")}>{text.trim() || "Кнопка"}</span>
                        </div>
                    </>
                )}
                <button type="submit" className="button">Вставить</button>
            </form>
            <button type="button" className="button markdown-link-close" aria-label="Закрыть"
                    onClick={() => dialog.current.close()}>
                <i className="fas fa-times" aria-hidden="true" />
            </button>
        </dialog>
    );
}

// Mount outside the editor form so Enter only submits the link.
export function openLinkDialog(input, cm, mode) {
    const container = document.createElement("div");
    document.body.append(container);
    const root = createRoot(container);
    function close() {
        root.unmount();
        container.remove();
        (cm || input).focus();
    }
    root.render(<LinkDialog input={input} cm={cm} mode={mode} onClose={close} />);
}
