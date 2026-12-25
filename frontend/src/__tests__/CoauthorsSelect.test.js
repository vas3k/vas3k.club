import { act } from "react";
import { render } from "../../test/render";
import CoauthorsSelect from "../components/CoauthorsSelect";
import ClubApi from "../lib/api.service";

it("searches coauthors by two letters after @ and excludes the author and existing coauthors", async () => {
    const users = [
        { slug: "author", full_name: "Екатерина" },
        { slug: "selected", full_name: "Ekaterina" },
        { slug: "match", full_name: "Екатерина Петрова" },
    ];
    const get = vi.spyOn(ClubApi, "get").mockResolvedValue({ users });
    const view = render(CoauthorsSelect, {
        id: "coauthors", searchUrl: "/search/users.json?q=", excludeSlug: "author", initialUsers: [users[1]],
    });
    try {
        const input = view.container.querySelector('[role="combobox"]');
        act(() => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(input, "@Ek");
            input.dispatchEvent(new Event("input", { bubbles: true }));
        });
        await act(async () => vi.waitFor(() => expect(get).toHaveBeenCalledWith("/search/users.json?q=Ek")));
        const options = view.container.querySelectorAll(".search-select-option");
        expect(options).toHaveLength(1);
        expect(options[0].textContent).toContain("@match");
        act(() => options[0].dispatchEvent(new MouseEvent("mousedown", { bubbles: true })));
        expect(view.container.querySelector('[name="coauthors"]').value).toBe("selected,match");
    } finally {
        view.unmount();
        get.mockRestore();
    }
});
