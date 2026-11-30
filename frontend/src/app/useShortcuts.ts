import { useEffect } from "react";
import { useNavigate } from "react-router-dom";

function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

/** 전역 단축키. 글자를 쓰는 중이거나 한글 입력기 조합 중에는 한 글자 단축키를 끈다. */
export function useShortcuts(openPalette: () => void) {
  const navigate = useNavigate();
  useEffect(() => {
    let gAt = 0;
    const onKey = (e: KeyboardEvent) => {
      if (e.isComposing) return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        openPalette();
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey || isTyping(e.target)) return;
      if (document.querySelector("[role=dialog], [role=alertdialog]")) return;
      const key = e.key.toLowerCase();
      if (Date.now() - gAt < 1000) {
        gAt = 0;
        const to = { h: "/", s: "/search", g: "/galaxy", c: "/categories" }[key];
        if (to) {
          e.preventDefault();
          navigate(to);
          return;
        }
      }
      if (key === "g") gAt = Date.now();
      else if (key === "/") {
        e.preventDefault();
        const input = document.querySelector<HTMLInputElement>("input[data-global-search]");
        if (input) input.focus();
        else {
          navigate("/search");
          setTimeout(() => document.querySelector<HTMLInputElement>("input[data-global-search]")?.focus(), 50);
        }
      } else if (key === "n") navigate("/?add=memo");
      else if (key === "u") navigate("/?add=url");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navigate, openPalette]);
}
