/** How the assistant looks. The API fills this into the page (apps/api/src/widget/page.py). */
export type Appearance = {
  color: string;
  position: "left" | "right";
  mode: "auto" | "light" | "dark";
  corners: "round" | "soft" | "square";
  title: string;
};

export type ChatConfig = Omit<Appearance, "position"> & {
  greeting: string;
  suggestions: string[];
  origins: string[]; // the websites that may hold this page
};

/** Black or white, whichever can be read on the business's color. */
export function textOn(color: string): string {
  const [r = 0, g = 0, b = 0] = [1, 3, 5].map((at) => {
    const part = parseInt(color.slice(at, at + 2), 16) / 255;
    return part <= 0.04045 ? part / 12.92 : ((part + 0.055) / 1.055) ** 2.4;
  });
  const luminance = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  return 1.05 / (luminance + 0.05) >= (luminance + 0.05) / 0.05 ? "#ffffff" : "#000000";
}
