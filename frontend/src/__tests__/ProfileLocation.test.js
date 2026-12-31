import mapboxgl from "mapbox-gl";
import { act } from "react";
import { render } from "../../test/render";
import { mountIslands } from "../core/islands";
import ProfileLocation from "../components/ProfileLocation";

const geolocate = { on: vi.fn() };
const marker = {
    setLngLat: vi.fn().mockReturnThis(),
    addTo: vi.fn().mockReturnThis(),
    remove: vi.fn(),
};
const map = {
    addControl: vi.fn(),
    on: vi.fn(),
    remove: vi.fn(),
    fitBounds: vi.fn(),
    flyTo: vi.fn(),
    zoomOut: vi.fn(),
};

vi.mock("mapbox-gl", () => ({
    default: {
        Map: vi.fn(function () { return map; }),
        Marker: vi.fn(function () { return marker; }),
        NavigationControl: vi.fn(),
        GeolocateControl: vi.fn(function () { return geolocate; }),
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
    defaultPin: { country: "Германия", city: "Берлин", coordinates: [13.32, 52.49], manual: false },
};

beforeEach(() => {
    vi.clearAllMocks();
    vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
});
afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
});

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
    expect(container.querySelector("[name=latitude]").disabled).toBe(true);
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

it("opens at the saved point and accepts a custom city without reusing the point", () => {
    const { container, unmount } = render(ProfileLocation, props);
    expect(mapboxgl.Map).toHaveBeenCalledWith(expect.objectContaining({ center: [13.32, 52.49], scrollZoom: false }));
    expect(marker.setLngLat).toHaveBeenCalledWith([13.32, 52.49]);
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
    expect(container.querySelector("[name=longitude]").disabled).toBe(true);
    expect(container.querySelector("[name=latitude]").disabled).toBe(true);
    expect(map.flyTo).not.toHaveBeenCalled();
    expect(map.fitBounds).not.toHaveBeenCalled();
    unmount();
});

it.each([true, false])("submits only manual pins and GPS locations (onboarding=%s)", onboarding => {
    const { container, unmount } = render(ProfileLocation, { ...props, onboarding });
    const form = document.createElement("form");
    document.body.append(form);
    form.append(container);
    const data = () => Object.fromEntries(new FormData(form));
    const select = (field, text) => {
        type(form.elements[field], text);
        act(() => form.elements[field].blur());
    };
    const fire = (event, lng, lat, detail = 1) => act(() => {
        for (const [name, handler] of map.on.mock.calls) {
            if (name === event) handler({ originalEvent: { detail }, lngLat: { wrap: () => ({ lng, lat }) } });
        }
    });
    const gps = geolocate.on.mock.calls.find(([event]) => event === "geolocate")[1];

    expect(data()).toEqual({ country: "Германия", city: "Берлин" });
    fire("dragend");
    fire("moveend");
    fire("zoomend");
    expect(marker.setLngLat).toHaveBeenCalledTimes(1);
    expect(data()).toEqual({ country: "Германия", city: "Берлин" });

    vi.useFakeTimers();
    const doubleClick = delay => {
        fire("click", 13.42, 52.54);
        act(() => vi.advanceTimersByTime(delay));
        fire("click", 13.42, 52.54, 2);
        fire("dblclick", 13.42, 52.54);
        act(() => vi.advanceTimersByTime(500));
    };
    doubleClick(100);
    expect(marker.setLngLat).toHaveBeenCalledTimes(1);
    expect(data()).toEqual({ country: "Германия", city: "Берлин" });
    fire("click", 13.41, 52.53);
    act(() => vi.advanceTimersByTime(149));
    expect(marker.setLngLat).toHaveBeenCalledTimes(1);
    act(() => vi.advanceTimersByTime(1));
    expect(marker.setLngLat).toHaveBeenLastCalledWith([13.41, 52.53]);
    expect(data()).toMatchObject({ latitude: "52.53", longitude: "13.41" });
    doubleClick(300);
    fire("zoomend");
    fire("dragend");
    fire("moveend");
    expect(marker.setLngLat).toHaveBeenLastCalledWith([13.41, 52.53]);
    expect(data()).toMatchObject({ latitude: "52.53", longitude: "13.41" });

    fire("click", 13.45, 52.51);
    select("country", "Австрия");
    act(() => vi.advanceTimersByTime(500));
    vi.useRealTimers();
    expect(data()).toEqual({ country: "Австрия", city: "" });
    select("city", "Вена");
    expect(data()).toEqual({ country: "Австрия", city: "Вена" });
    expect(marker.setLngLat).toHaveBeenLastCalledWith([16.37, 48.2]);
    act(() => gps({ coords: { latitude: 48.21, longitude: 16.38 } }));
    expect(data()).toMatchObject({ latitude: "48.21", longitude: "16.38" });
    select("city", "Своя деревня");
    expect(data()).toEqual({ country: "Австрия", city: "Своя деревня" });
    expect(marker.remove).toHaveBeenCalledTimes(marker.addTo.mock.calls.length);

    select("country", "Германия");
    select("city", "Берлин");
    expect(marker.setLngLat).toHaveBeenLastCalledWith([13.32, 52.49]);
    expect(data()).toEqual({ country: "Германия", city: "Берлин" });
    unmount();
    form.remove();
});

it("restores the saved point when returning to the original city", () => {
    const { container, unmount } = render(ProfileLocation, {
        ...props, cities: { Германия: { Берлин: [13.4, 52.5], Мюнхен: [11.58, 48.14] } },
    });
    const city = container.querySelector("[name=city]");
    for (const name of ["Мюнхен", "Берлин"]) {
        type(city, name);
        act(() => city.blur());
    }
    expect(mapboxgl.Marker).toHaveBeenCalledTimes(1);
    expect(marker.setLngLat).toHaveBeenLastCalledWith([13.32, 52.49]);
    expect(map.flyTo).toHaveBeenLastCalledWith(expect.objectContaining({ center: [13.32, 52.49] }));
    expect(container.querySelector("[name=latitude]").disabled).toBe(true);
    unmount();
});

it("zooms out only on two nearby right clicks without moving the pin", () => {
    const { container, unmount } = render(ProfileLocation, props);
    const contextMenu = map.on.mock.calls.find(([name]) => name === "contextmenu")[1];
    const lngLat = { lng: 13.41, lat: 52.53 };
    const rightClick = (timeStamp, x) => contextMenu({
        originalEvent: { button: 2, timeStamp }, point: { x, dist: other => Math.abs(x - other.x) }, lngLat,
    });
    rightClick(100, 10);
    rightClick(900, 10);
    rightClick(950, 50);
    expect(map.zoomOut).not.toHaveBeenCalled();
    rightClick(1100, 51);
    expect(map.zoomOut).toHaveBeenCalledExactlyOnceWith({ around: lngLat });
    expect(marker.setLngLat).toHaveBeenCalledTimes(1);
    expect(container.querySelector("[name=latitude]").disabled).toBe(true);
    unmount();
});

it("resubmits the manual pin after a validation error", () => {
    const { container, unmount } = render(ProfileLocation, { ...props, defaultPin: { ...props.defaultPin, manual: true } });
    const latitude = container.querySelector("[name=latitude]");
    expect(latitude.disabled).toBe(false);
    expect(latitude.value).toBe("52.49");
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
    expect(marker.setLngLat).toHaveBeenLastCalledWith([16.37, 48.2]);
    const data = new FormData(form);
    expect(data.getAll("country")).toEqual(["Австрия"]);
    expect(data.getAll("city")).toEqual(["Вена"]);
    expect(data.has("latitude")).toBe(false);
    form.remove();
});
