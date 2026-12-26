import { act } from "react";
import { render } from "../../test/render";
import RoomSelect from "../components/RoomSelect";

let view;
afterEach(() => {
    view?.unmount();
    vi.unstubAllGlobals();
});

it("selects a room and removes room-only distribution when returning to the main feed", async () => {
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
    view = render(RoomSelect, {
        name: "room",
        onlyName: "is_room_only",
        rooms: [{ slug: "books", title: "Книги", color: "#ffc000" }],
    });
    const button = view.container.querySelector("button");
    const room = view.container.querySelector('input[name="room"]');
    expect(room.value).toBe("");
    await act(async () => button.click());
    await act(async () => document.querySelector(".destination-list button").click());
    expect(room.value).toBe("books");
    expect(button.textContent).toContain("Книги");
    const onlyRoom = view.container.querySelector('[name="is_room_only"]');
    expect(onlyRoom.checked).toBe(false);
    await act(async () => onlyRoom.click());
    expect(onlyRoom.checked).toBe(true);
    await act(async () => button.click());
    await act(async () => document.querySelector(".destination-list button").click());
    expect(room.value).toBe("");
    expect(view.container.querySelector('[name="is_room_only"]')).toBeNull();
    expect(button.textContent).toContain("Добавить комнату");
});

it("moves focus through filtered rooms and closes on Escape without changing the selection", async () => {
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
    view = render(RoomSelect, {
        name: "room",
        rooms: [
            { slug: "books", title: "Книги" },
            { slug: "travel", title: "Путешествия" },
            { slug: "cinema", title: "Кино" },
        ],
    });
    const button = view.container.querySelector("button");
    const press = key => act(async () => {
        document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
    });
    const focus = vi.spyOn(HTMLInputElement.prototype, "focus");
    await act(async () => button.click());
    expect(focus).toHaveBeenCalledWith({ preventScroll: true });
    focus.mockRestore();
    expect(document.activeElement).toBe(document.querySelector(".destination-search input"));
    const filter = value => act(async () => {
        const input = document.querySelector(".destination-search input");
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, value);
        input.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await filter("к");
    await press("ArrowDown");
    expect(document.activeElement.textContent).toBe("Книги");
    await press("ArrowDown");
    expect(document.activeElement.textContent).toBe("Кино");
    await press("ArrowUp");
    expect(document.activeElement.textContent).toBe("Книги");
    await press("ArrowUp");
    expect(document.activeElement).toBe(document.querySelector(".destination-search input"));
    await press("Escape");
    expect(document.querySelector(".destination-panel")).toBeNull();
    expect(view.container.querySelector('[name="room"]').value).toBe("");

    await act(async () => button.click());
    await filter("кино");
    await press("Enter");
    expect(view.container.querySelector('[name="room"]').value).toBe("cinema");
});
