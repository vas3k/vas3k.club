import mapboxgl from "mapbox-gl";
import { act } from "react";
import { render } from "../../test/render";
import { mountIslands } from "../core/islands";
import ProfileLocation from "../components/ProfileLocation";

const map = {
    addControl: vi.fn(),
    on: vi.fn(),
    remove: vi.fn(),
    fitBounds: vi.fn(),
    flyTo: vi.fn(),
    getCenter: () => ({ wrap: () => ({ lng: 13.41, lat: 52.53 }) }),
};

vi.mock("mapbox-gl", () => ({
    default: {
        Map: vi.fn(function () { return map; }),
        NavigationControl: vi.fn(),
        GeolocateControl: vi.fn(function () { return { on: vi.fn() }; }),
        LngLatBounds: class {
            points = [];
            extend(point) { this.points.push(point); }
            isEmpty() { return !this.points.length; }
        },
    },
}));

const props = {
    countryFlags: { Германия: "🇩🇪", Австрия: "🇦🇹", Австралия: "🇦🇺" },
    cities: { Германия: { Берлин: [13.4, 52.5] }, Австрия: { Вена: [16.37, 48.2] } },
    initialCountry: "Германия",
    initialCity: "Берлин",
    defaultLongitude: 13.32,
    defaultLatitude: 52.49,
};

beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => vi.unstubAllGlobals());

function type(input, text) {
    act(() => {
        input.focus();
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, text);
        input.dispatchEvent(new Event("input", { bubbles: true }));
    });
}

it("filters countries by prefix, resets the city and moves only on selection", () => {
    const { container, unmount } = render(ProfileLocation, { ...props, initialCity: "Berlin" });
    const city = () => container.querySelector("[name=city]");
    expect(city().value).toBe("Berlin");
    const country = container.querySelector("[name=country]");
    type(country, "вст");
    expect(container.querySelectorAll('[role="option"]')).toHaveLength(0);
    act(() => country.blur());
    expect(country.value).toBe("Германия");
    type(country, "аВсТрИ");
    const options = container.querySelectorAll('[role="option"]');
    expect(options).toHaveLength(1);
    expect(options[0].textContent).toContain("🇦🇹");
    expect(map.fitBounds).not.toHaveBeenCalled();
    act(() => options[0].dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
    expect(country.value).toBe("Австрия");
    expect(city().value).toBe("");
    expect(map.fitBounds.mock.calls[0][0].points).toEqual([[16.37, 48.2]]);
    type(city(), "вен");
    expect(map.flyTo).not.toHaveBeenCalled();
    act(() => container.querySelector('[role="option"]').dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
    expect(city().value).toBe("Вена");
    expect(map.flyTo).toHaveBeenCalledWith(expect.objectContaining({ center: [16.37, 48.2] }));
    expect(container.querySelector("[name=latitude]").value).toBe("48.2");
    unmount();
});

it("limits city suggestions to 15 but searches the entire country list", () => {
    const cities = Object.fromEntries(Array.from({ length: 200 }, (_, i) => [`Город ${i}`, [10, 20]]));
    const { container, unmount } = render(ProfileLocation, { ...props, cities: { Германия: cities }, initialCity: "" });
    const city = container.querySelector("[name=city]");
    act(() => city.dispatchEvent(new KeyboardEvent("keydown", { key: "ArrowDown", bubbles: true })));
    const options = container.querySelectorAll('[role="option"]');
    expect(options).toHaveLength(15);
    expect(options[14].textContent).toContain("Город 14");
    type(city, "город 199");
    expect(container.querySelectorAll('[role="option"]')).toHaveLength(1);
    act(() => city.blur());
    expect(city.value).toBe("Город 199");
    expect(map.flyTo).toHaveBeenCalledWith(expect.objectContaining({ center: [10, 20] }));
    unmount();
});

it("opens at the saved point and keeps manual moves without recentering on the city", () => {
    const { container, unmount } = render(ProfileLocation, props);
    expect(mapboxgl.Map).toHaveBeenCalledWith(expect.objectContaining({ center: [13.32, 52.49], scrollZoom: false }));
    const moveEnd = map.on.mock.calls.find(([event]) => event === "moveend")[1];
    act(() => moveEnd());
    const city = container.querySelector("[name=city]");
    type(city, "Бер");
    const options = container.querySelectorAll('[role="option"]');
    expect(options[1].textContent).toContain("Оставить «Бер»");
    act(() => options[1].dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
    expect(city.value).toBe("Бер");
    type(city, "Берлинский");
    act(() => city.blur());
    expect(city.value).toBe("Берлинский");
    expect(container.querySelectorAll("[name=city]")).toHaveLength(1);
    expect(Number(container.querySelector("[name=longitude]").value)).toBe(13.41);
    expect(Number(container.querySelector("[name=latitude]").value)).toBe(52.53);
    expect(map.flyTo).not.toHaveBeenCalled();
    expect(map.fitBounds).not.toHaveBeenCalled();
    unmount();
});

it("keeps onboarding coordinates approximate until the pin is moved manually", () => {
    const { container, unmount } = render(ProfileLocation, { ...props, onboarding: true });
    const latitude = container.querySelector("[name=latitude]");
    const fire = name => act(() => map.on.mock.calls.find(([event]) => event === name)[1]());
    fire("moveend");
    expect(latitude.disabled).toBe(true);
    fire("dragend");
    fire("moveend");
    expect(latitude.disabled).toBe(false);
    expect(latitude.value).toBe("52.53");
    unmount();
});

it("preserves native location inputs when React loads late", async () => {
    const form = document.createElement("form");
    document.body.append(form);
    form.innerHTML = `<div data-island="ProfileLocation">
        <select name="country" data-initial-prop="initialCountry"><option>Германия</option><option>Австрия</option></select>
        <input name="city" data-initial-prop="initialCity">
    </div>`;
    form.firstElementChild.dataset.props = JSON.stringify({ ...props, onboarding: true });
    form.elements.country.value = "Австрия";
    form.elements.city.value = "Вена";
    await act(async () => mountIslands(form));
    expect(form.querySelectorAll('[role="combobox"]')).toHaveLength(2);
    const data = new FormData(form);
    expect(data.getAll("country")).toEqual(["Австрия"]);
    expect(data.getAll("city")).toEqual(["Вена"]);
    expect(data.has("latitude")).toBe(false);
    form.remove();
});
