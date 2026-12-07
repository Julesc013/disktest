"""Select uniquely identified prompt occurrences without rendering or executing UI."""
import re


def prompt_frames(prompts, selectors):
    """Bind frame -> exact observed occurrence, optionally with its preceding action.

    A label alone is never sufficient for recurring prompts. Explicit occurrence
    numbers begin at one. Parent/action predicates use the immediately preceding
    actual answered prompt, not text inferred from a screenshot.
    """
    bindings = {}
    for name, selector in selectors.items():
        if (not re.fullmatch(r"[a-z0-9-]+", name) or set(selector) - {"prefix", "occurrence", "after", "answer"}
                or not isinstance(selector.get("prefix"), str) or not selector["prefix"]):
            raise ValueError("Invalid prompt-frame selector: " + name)
        matches = []
        for index, prompt in enumerate(prompts):
            if not prompt["prompt"].startswith(selector["prefix"]):
                continue
            if "answer" in selector and prompt["answer"].strip() != selector["answer"]:
                continue
            if "after" in selector:
                parent = selector["after"]
                if (not isinstance(parent, list) or len(parent) != 2 or not index
                        or not prompts[index-1]["prompt"].startswith(parent[0])
                        or prompts[index-1]["answer"].strip() != parent[1]):
                    continue
            matches.append(index)
        if "occurrence" in selector:
            occurrence = selector["occurrence"]
            if type(occurrence) is not int or not 0 < occurrence <= len(matches):
                raise ValueError("Missing prompt occurrence: " + name)
            index = matches[occurrence-1]
        else:
            if len(matches) != 1:
                raise ValueError("Prompt selector must match exactly one decision: " + name)
            index = matches[0]
        bindings[name] = {"selector": selector, "prompt_index": index,
                          "byte_offset": prompts[index]["byte_offset"]}
    return bindings
