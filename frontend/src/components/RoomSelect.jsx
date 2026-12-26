import { useState } from "react";
import { Popover, PopoverButton, PopoverPanel } from "@headlessui/react";
import { isMobile } from "../lib/utils";

function focusRoomSearch(input) {
    if (input && !isMobile()) input.focus({ preventScroll: true });
}

function Destination({ room }) {
    return (
        <>
            <span className="destination-icon">
                {room.image ? <img src={room.image} alt="" loading="lazy" /> : <i className="fas fa-door-open" />}
            </span>
            <span className="destination-name">{room.title}</span>
        </>
    );
}

function Destinations({ rooms, selected, onSelect }) {
    const [query, setQuery] = useState("");
    const search = query.trim().toLowerCase();
    const matches = rooms.filter((room) =>
        `${room.title} ${room.slug}`.toLowerCase().includes(search),
    );

    return (
        <>
            <label className="destination-search">
                <i className="fas fa-search" />
                <input
                    ref={focusRoomSearch}
                    type="text"
                    autoComplete="off"
                    placeholder="Найти комнату"
                    onChange={(event) => setQuery(event.target.value)}
                    onKeyDown={(event) => {
                        if (event.key === "Enter" && !event.nativeEvent.isComposing) {
                            event.preventDefault();
                            if (matches.length === 1) onSelect(matches[0]);
                        }
                    }}
                />
            </label>
            <div className="destination-list">
                {selected && !search && (
                    <button type="button" onClick={() => onSelect(null)}>
                        <span className="destination-icon"><i className="fas fa-times" /></span>
                        Убрать комнату
                    </button>
                )}
                {matches.map((room) => (
                    <button
                        type="button"
                        key={room.slug}
                        style={{ "--room-color": room.color }}
                        onClick={() => onSelect(room)}
                    >
                        <Destination room={room} />
                        {selected?.slug === room.slug && <i className="fas fa-check" />}
                    </button>
                ))}
                {!matches.length && <p>Нет такой комнаты</p>}
            </div>
        </>
    );
}

function navigateRooms(event) {
    if (event.nativeEvent.isComposing || !["ArrowDown", "ArrowUp"].includes(event.key)) return;

    event.preventDefault();
    const items = [...event.currentTarget.querySelectorAll("input, button")];
    const step = event.key === "ArrowDown" ? 1 : -1;
    const index = items.indexOf(event.target);
    items[(index + step + items.length) % items.length].focus();
}

export default function RoomSelect({ name, id, rooms = [], initialValue = "", roomOnly, onlyName }) {
    const [selected, setSelected] = useState(() => rooms.find((room) => room.slug === initialValue));
    const [onlyRoom, setOnlyRoom] = useState(Boolean(initialValue && roomOnly));

    return (
        <>
            <input type="hidden" name={name} value={selected?.slug || ""} />
            <Popover className="destination">
                <PopoverButton id={id} className="destination-button" style={{ "--room-color": selected?.color }}>
                    {selected ? (
                        <>
                            <Destination room={selected} />
                            <i className="fas fa-chevron-down" />
                        </>
                    ) : (
                        <><i className="fas fa-plus" /> Добавить комнату</>
                    )}
                </PopoverButton>
                <PopoverPanel anchor="bottom start" className="destination-panel" onKeyDown={navigateRooms}>
                    {({ close }) => (
                        <Destinations rooms={rooms} selected={selected} onSelect={(room) => {
                            setSelected(room);
                            if (!room) setOnlyRoom(false);
                            close();
                        }} />
                    )}
                </PopoverPanel>
            </Popover>
            {selected && (
                <label className="article-room-only">
                    <input type="checkbox" name={onlyName} checked={onlyRoom} onChange={(event) => setOnlyRoom(event.target.checked)} />
                    Только для комнаты
                </label>
            )}
        </>
    );
}
