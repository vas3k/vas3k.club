import { useEffect, useEffectEvent, useRef, useState } from "react";
import { Combobox, ComboboxButton, ComboboxInput, ComboboxOption, ComboboxOptions } from "@headlessui/react";
import mapboxgl from "mapbox-gl";
import "mapbox-gl/dist/mapbox-gl.css";
import "../../static/css/components/location-select.css";
import "../../static/css/components/search-select.css";

const PIN_DELAY_MS = 150;
const RIGHT_DOUBLE_CLICK_MS = 400;

function LocationField({ name, label, placeholder, value, options, icons = {}, limit, allowCustom = false, onSelect }) {
    const [query, setQuery] = useState(null);
    const text = query ?? value;
    const typed = query?.trim() || "";
    const prefix = typed.toLowerCase();
    const matches = prefix ? options.filter(option => option.toLowerCase().startsWith(prefix)) : options;
    const exact = prefix && matches.find(option => option.toLowerCase() === prefix);
    const visible = limit ? matches.slice(0, limit) : matches;
    const icon = Object.hasOwn(icons, text) && icons[text];

    function select(next) {
        if (!next) return;
        setQuery(null);
        if (next !== value) onSelect(next);
    }

    function commit() {
        if (query === null) return;
        if (exact || allowCustom) select(exact || typed);
        else setQuery(null);
    }

    return (
        <div className="search-select location-field">
            <label htmlFor={name}>{label}</label>
            <Combobox immediate value={text} onChange={select}>
                <div className="search-select-control">
                    {icon && <span aria-hidden="true">{icon}</span>}
                    <ComboboxInput
                        id={name} name={name} type="text" required autoComplete="off" spellCheck={false}
                        placeholder={placeholder} maxLength={allowCustom ? 120 : undefined}
                        value={text}
                        onFocus={event => event.target.select()}
                        onChange={event => setQuery(event.target.value)}
                        onBlur={commit}
                        onKeyDown={event => {
                            if (event.key === "Escape") setQuery(null);
                        }}
                    />
                    <ComboboxButton aria-label={placeholder}><i className="fas fa-chevron-down" /></ComboboxButton>
                </div>
                <ComboboxOptions className="search-select-options" modal={false}>
                    {visible.map(option => (
                        <ComboboxOption className="search-select-option" key={option} value={option}>
                            {icons[option] && <span aria-hidden="true">{icons[option]}</span>}
                            <span className="search-select-option-text">{option}</span>
                            <span className="search-select-check">✓</span>
                        </ComboboxOption>
                    ))}
                    {allowCustom && typed && !exact && (
                        <ComboboxOption className="search-select-option" value={typed}>
                            <span className="search-select-option-text">Оставить «{typed}»</span>
                        </ComboboxOption>
                    )}
                    {!matches.length && !allowCustom && (
                        <div className="search-select-hint">Выберите страну из списка</div>
                    )}
                </ComboboxOptions>
            </Combobox>
        </div>
    );
}

function enableRightClickZoomOut(map) {
    // Browsers don't emit dblclick for the secondary button.
    let lastRightClick;
    map.on("contextmenu", ({ originalEvent, point, lngLat }) => {
        if (originalEvent.button !== 2) return;
        const time = originalEvent.timeStamp;
        if (lastRightClick && time - lastRightClick.time < RIGHT_DOUBLE_CLICK_MS && point.dist(lastRightClick.point) < 6) {
            lastRightClick = null;
            map.zoomOut({ around: lngLat });
        } else {
            lastRightClick = { time, point };
        }
    });
}

export default function ProfileLocation({
    countryFlags, cities, initialCountry, initialCity, defaultPin, peopleUrl, onboarding = false,
}) {
    const countries = Object.keys(countryFlags);
    const [country, setCountry] = useState(initialCountry || "");
    const [city, setCity] = useState(initialCity || "");
    const options = cities[country] || {};
    const mapRef = useRef(null);
    const markerRef = useRef(null);
    const clickTimer = useRef(null);
    const container = useRef(null);
    const [pin, setPin] = useState(() => pinForCity(city));
    const currentPin = useEffectEvent(() => pin);
    const [error, setError] = useState("");

    function pinForCity(name) {
        if (country === defaultPin?.country && name === defaultPin.city) return defaultPin;

        const coordinates = options[name];
        return Array.isArray(coordinates) ? { coordinates, manual: false } : null;
    }

    function updatePin(next) {
        clearTimeout(clickTimer.current);
        setPin(next);
    }

    useEffect(() => {
        let map;
        try {
            map = new mapboxgl.Map({
                container: container.current,
                accessToken: "pk.eyJ1IjoidmFzM2siLCJhIjoiY2thZ254NXVwMDhkbjJ5dDk5eGh5Y21wbyJ9.wYXG58PrErQfRHTflvdSfA",
                style: "mapbox://styles/mapbox/outdoors-v12",
                center: pin?.coordinates ?? [0, 0],
                zoom: pin ? 8 : 1,
                maxZoom: 14,
                attributionControl: false,
                scrollZoom: false,
            });
            map.addControl(new mapboxgl.NavigationControl(), "top-right");
            const geolocate = new mapboxgl.GeolocateControl({ showUserLocation: false });
            map.addControl(geolocate, "top-right");

            function placePin(lng, lat) {
                updatePin({ coordinates: [Number(lng.toFixed(6)), Number(lat.toFixed(6))], manual: true });
            }

            // Undo the first click on a double-click and let Mapbox handle zoom.
            let previousPin;
            map.on("click", ({ lngLat, originalEvent }) => {
                clearTimeout(clickTimer.current);
                if (originalEvent.detail === 2) {
                    setPin(previousPin);
                    return;
                }

                previousPin = currentPin();
                const { lng, lat } = lngLat.wrap();
                clickTimer.current = setTimeout(() => placePin(lng, lat), PIN_DELAY_MS);
            });
            map.on("dblclick", () => clearTimeout(clickTimer.current));

            enableRightClickZoomOut(map);
            geolocate.on("geolocate", ({ coords }) => placePin(coords.longitude, coords.latitude));
            mapRef.current = map;
        } catch (failure) {
            setError(failure.message);
        }
        return () => {
            clearTimeout(clickTimer.current);
            markerRef.current?.remove();
            markerRef.current = null;
            map?.remove();
        };
    }, []);

    useEffect(() => {
        if (!mapRef.current) return;
        if (!pin) {
            markerRef.current?.remove();
            markerRef.current = null;
            return;
        }

        if (markerRef.current) {
            markerRef.current.setLngLat(pin.coordinates);
            return;
        }

        const element = document.createElement("div");
        element.className = "location-select-target";
        element.textContent = "📍";
        markerRef.current = new mapboxgl.Marker({ element, anchor: "bottom" })
            .setLngLat(pin.coordinates)
            .addTo(mapRef.current);
    }, [pin]);

    function changeCountry(next) {
        updatePin(null);
        setCountry(next);
        setCity("");

        const bounds = new mapboxgl.LngLatBounds();
        for (const point of Object.values(cities[next] || {})) bounds.extend(point);
        if (!bounds.isEmpty()) {
            mapRef.current?.fitBounds(bounds, { padding: 30, maxZoom: 7, duration: 700 });
        }
    }

    function changeCity(next) {
        const nextPin = pinForCity(next);
        setCity(next);
        updatePin(nextPin);
        if (nextPin) {
            mapRef.current?.flyTo({ center: nextPin.coordinates, zoom: 10, duration: 700 });
        }
    }

    return (
        <>
            <div className="profile-editor-pair profile-location">
                <LocationField name="country" label="Страна" placeholder="Выберите страну"
                    value={country} options={countries} icons={countryFlags} onSelect={changeCountry} />
                <LocationField key={country} name="city" label="Город" placeholder="Выберите или введите город"
                    value={city} options={Object.keys(options)} limit={15} onSelect={changeCity} allowCustom />
            </div>
            <p>
                Кликните по карте, чтобы поставить маркер в нужном вам месте.
                {!onboarding && <> <a href={peopleUrl}>Карта участников</a></>}
            </p>
            <div className="location-select">
                <div ref={container} className="location-select-map" />
                {error && <div role="alert">Не удалось загрузить карту: {error}</div>}
                <input type="hidden" name="latitude" disabled={!pin?.manual} value={pin?.coordinates[1] ?? ""} />
                <input type="hidden" name="longitude" disabled={!pin?.manual} value={pin?.coordinates[0] ?? ""} />
            </div>
        </>
    );
}
