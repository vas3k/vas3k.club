import { Popover, PopoverButton, PopoverPanel } from "@headlessui/react";
import { openLinkDialog } from "./LinkDialog";
import { insertSpoiler, markdownSelection } from "../lib/markdown-selection";

const styles = [
    ["Жирный", "bold", "**"],
    ["Курсив", "italic", "*"],
    ["Зачёркнутый", "strikethrough", "~~"],
    ["Цитата", "quote-left", "> "],
    ["Код", "code", "`"],
    ["Список", "list-ul", "- "],
    ["Кнопка", "button", (input, cm) => openLinkDialog(input, cm, "button")],
    ["Спойлер", "eye-slash", insertSpoiler],
];

function format(input, cm, marker) {
    if (typeof marker === "function") return marker(input, cm);

    const block = marker === "> " || marker === "- ";
    const { text, replace } = markdownSelection(input, cm, block);
    if (block) {
        const lines = text.split("\n");
        const remove = lines.every(line => line.startsWith(marker));
        replace(lines.map(line => remove ? line.slice(marker.length) : marker + line).join("\n"));
    } else if (marker === "`" && text.includes("\n")) {
        replace("```\n" + text + "\n```");
    } else {
        const markdown = text ? text.replace(/^.+$/gm, line => marker + line + marker) : marker + marker;
        replace(markdown, text ? markdown.length : marker.length);
    }
}

export default function CommentToolbar({ input, cm, fileInput, markdownGuideUrl }) {
    return (
        <>
            <button type="button" title="Загрузить картинку" aria-label="Загрузить картинку" onClick={() => fileInput.click()}>
                <i className="fas fa-image" />
            </button>
            <button type="button" title="Вставить ссылку" aria-label="Вставить ссылку" onClick={() => openLinkDialog(input, cm)}>
                <i className="fas fa-link" />
            </button>
            <Popover>
                <PopoverButton title="Стили" aria-label="Стили">Aa <i className="fas fa-angle-down" /></PopoverButton>
                <PopoverPanel anchor="top start" className="comment-styles">
                    {({ close }) => (
                        <>
                            {styles.map(([title, icon, marker]) => (
                                <button type="button" key={icon} onClick={() => {
                                    close();
                                    format(input, cm, marker);
                                }}>
                                    <i className={"fas fa-" + icon} aria-hidden="true" /> {title}
                                </button>
                            ))}
                            <a href={markdownGuideUrl} target="_blank" rel="noreferrer" onClick={() => close()}>
                                <i className="far fa-question-circle" aria-hidden="true" /> Шпаргалка
                            </a>
                        </>
                    )}
                </PopoverPanel>
            </Popover>
        </>
    );
}
