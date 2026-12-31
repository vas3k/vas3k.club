import { useEffect, useRef, useState } from "react";
import { Combobox, ComboboxButton, ComboboxInput, ComboboxOption, ComboboxOptions } from "@headlessui/react";
import mapboxgl from "mapbox-gl";
import "mapbox-gl/dist/mapbox-gl.css";
import "../../static/css/components/location-select.css";
import "../../static/css/components/search-select.css";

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

export default function ProfileLocation({
    countryFlags, cities, initialCountry, initialCity, defaultLatitude = 0, defaultLongitude = 0, peopleUrl,
    onboarding = false, precise = false,
}) {
    const countries = Object.keys(countryFlags);
    const [country, setCountry] = useState(initialCountry || "");
    const [city, setCity] = useState(initialCity || "");
    const options = cities[country] || {};
    const mapRef = useRef(null);
    const container = useRef(null);
    const [coordinates, setCoordinates] = useState(() => {
        if (onboarding && !precise && Array.isArray(options[city])) return options[city];
        return [Number(defaultLongitude), Number(defaultLatitude)];
    });
    const [manual, setManual] = useState(precise);
    const [error, setError] = useState("");

    useEffect(() => {
        let map;
        try {
            map = new mapboxgl.Map({
                container: container.current,
                accessToken: "pk.eyJ1IjoidmFzM2siLCJhIjoiY2thZ254NXVwMDhkbjJ5dDk5eGh5Y21wbyJ9.wYXG58PrErQfRHTflvdSfA",
                style: "mapbox://styles/mapbox/outdoors-v12",
                center: coordinates,
                zoom: coordinates[0] || coordinates[1] ? 8 : 1,
                maxZoom: 14,
                attributionControl: false,
                scrollZoom: false,
            });
            map.addControl(new mapboxgl.NavigationControl(), "top-right");
            const geolocate = new mapboxgl.GeolocateControl();
            map.addControl(geolocate, "top-right");
            geolocate.on("geolocate", () => setManual(true));
            map.on("dragend", () => setManual(true));
            mapRef.current = map;
            map.on("moveend", () => {
                const { lng, lat } = map.getCenter().wrap();
                setCoordinates([Number(lng.toFixed(6)), Number(lat.toFixed(6))]);
            });
        } catch (failure) {
            setError(failure.message);
        }
        return () => map?.remove();
    }, []);

    function changeCountry(next) {
        setManual(false);
        setCountry(next);
        setCity("");

        const bounds = new mapboxgl.LngLatBounds();
        for (const point of Object.values(cities[next] || {})) bounds.extend(point);
        if (!bounds.isEmpty()) {
            mapRef.current?.fitBounds(bounds, { padding: 30, maxZoom: 7, duration: 700 });
        }
    }

    function changeCity(next) {
        setCity(next);
        const center = options[next];
        if (Array.isArray(center)) {
            setManual(false);
            mapRef.current?.flyTo({ center, zoom: 10, duration: 700 });
            setCoordinates(center);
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
            <p>Можете выбрать точку, где вас отображать на {onboarding ? "карте участников" : <a href={peopleUrl}>карте участников</a>}.</p>
            <div className="location-select">
                <div ref={container} className="location-select-map" />
                <div className="location-select-target">📍</div>
                {error && <div role="alert">Не удалось загрузить карту: {error}</div>}
                <input type="hidden" name="latitude" disabled={onboarding && !manual} value={coordinates[1]} />
                <input type="hidden" name="longitude" disabled={onboarding && !manual} value={coordinates[0]} />
            </div>
        </>
    );
}
