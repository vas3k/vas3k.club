import { useRef } from "react";
import { Combobox, ComboboxButton, ComboboxInput, ComboboxOptions, ComboboxOption } from "@headlessui/react";
import "../../static/css/components/search-select.css";

export default function SearchSelect({
    id,
    name,
    label,
    placeholder,
    selected,
    onChange,
    items,
    query,
    onQueryChange,
    multiple = false,
    maxItems = 10,
    hint = "",
    emptyMessage = "Ничего не найдено",
    error = "",
    loading = false,
}) {
    const input = useRef(null);
    const trigger = useRef(null);
    const values = multiple ? selected : selected ? [selected] : [];
    const full = multiple && values.length >= maxItems;
    const message = error || hint || (!loading && !items.length && emptyMessage);

    return (
        <div className="search-select">
            <input type="hidden" name={name} value={values.map((item) => item.value).join(",")} />
            <Combobox
                value={selected}
                by="value"
                multiple={multiple}
                immediate
                onChange={(value) => {
                    onChange(value);
                    onQueryChange("");
                }}
                onClose={() => onQueryChange("")}
            >
                {({ open }) => (
                    <>
                        {multiple && (
                            <div className="search-select-values">
                                {values.map((item) => (
                                    <span className="search-select-chip" key={item.value}>
                                        {item.image && <img src={item.image} alt="" />}
                                        <span title={item.label}>{item.label}</span>
                                        <button
                                            type="button"
                                            onClick={() => {
                                                onChange(values.filter((value) => value.value !== item.value));
                                                input.current?.focus();
                                            }}
                                        >
                                            ×
                                        </button>
                                    </span>
                                ))}
                            </div>
                        )}
                        <ComboboxButton ref={trigger} hidden />
                        <div className="search-select-control">
                            <div className="search-select-entry">
                                <ComboboxInput
                                    ref={input}
                                    id={id}
                                    aria-label={label}
                                    aria-describedby={open && message ? id + "-hint" : undefined}
                                    type="text"
                                    autoComplete="off"
                                    autoCapitalize="none"
                                    spellCheck={false}
                                    placeholder={full ? `Добавлено ${maxItems} соавторов` : placeholder}
                                    value={open ? query : multiple ? "" : selected?.label || ""}
                                    onChange={(event) => onQueryChange(event.target.value)}
                                    onClick={() => {
                                        if (!open) trigger.current?.click();
                                    }}
                                    onKeyDown={(event) => {
                                        if (event.key === "Enter" && !open && !event.nativeEvent.isComposing)
                                            event.preventDefault();
                                    }}
                                />
                                {!multiple && selected && (
                                    <button
                                        type="button"
                                        className="search-select-clear"
                                        aria-label="Очистить выбор"
                                        onClick={() => {
                                            onChange(null);
                                            onQueryChange("");
                                            input.current?.focus();
                                        }}
                                    >
                                        ×
                                    </button>
                                )}
                                {loading && <span className="search-select-loading" role="status" />}
                            </div>
                        </div>
                        <ComboboxOptions className="search-select-options" modal={false}>
                            {items.map((item) => (
                                <ComboboxOption
                                    key={item.value}
                                    value={item}
                                    disabled={full && !values.some((value) => value.value === item.value)}
                                    className="search-select-option"
                                >
                                    {item.image && (
                                        <img className="search-select-avatar" src={item.image} alt="" loading="lazy" />
                                    )}
                                    <span className="search-select-option-text">
                                        {item.create ? `Создать «${item.label}»` : item.label}
                                        {item.detail && <small>{item.detail}</small>}
                                    </span>
                                    <span className="search-select-check">
                                        ✓
                                    </span>
                                </ComboboxOption>
                            ))}
                            {message && (
                                <div id={`${id}-hint`} className="search-select-hint" role={error ? "alert" : undefined}>
                                    {message}
                                </div>
                            )}
                        </ComboboxOptions>
                    </>
                )}
            </Combobox>
        </div>
    );
}
