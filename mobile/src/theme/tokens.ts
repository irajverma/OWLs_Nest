export type ThemeMode = "light" | "dark";

export interface OwlThemeColors {
  background: string;
  surface: string;
  surfaceSubtle: string;
  border: string;
  foreground: string;
  mutedForeground: string;
  primary: string;
  primaryForeground: string;
  accentSoft: string;
  honey: string;
  apricot: string;
  successBg: string;
  successBorder: string;
  successFg: string;
  warningBg: string;
  warningBorder: string;
  warningFg: string;
  dangerBg: string;
  dangerBorder: string;
  dangerFg: string;
  infoBg: string;
  infoBorder: string;
  infoFg: string;
}

export const LIGHT_THEME: OwlThemeColors = {
  background: "#F5F7EF",
  surface: "#FFFFFF",
  surfaceSubtle: "#EBF2EB",
  border: "#CFE0D1",
  foreground: "#26342D",
  mutedForeground: "#4B5E54",
  primary: "#14564A",
  primaryForeground: "#FFFFFF",
  accentSoft: "#E0EDE1",
  honey: "#F0CF72",
  apricot: "#D98260",
  successBg: "#ECFDF3",
  successBorder: "#86EFAC",
  successFg: "#15803D",
  warningBg: "#FFFBEB",
  warningBorder: "#FDE68A",
  warningFg: "#B45309",
  dangerBg: "#FEF2F2",
  dangerBorder: "#FECACA",
  dangerFg: "#DC2626",
  infoBg: "#EFF6FF",
  infoBorder: "#BFDBFE",
  infoFg: "#1D4ED8",
};

export const DARK_THEME: OwlThemeColors = {
  background: "#101A16",
  surface: "#17241F",
  surfaceSubtle: "#1F3029",
  border: "#2C423A",
  foreground: "#F5F7EF",
  mutedForeground: "#B6C9BE",
  primary: "#348474",
  primaryForeground: "#FFFFFF",
  accentSoft: "#233A32",
  honey: "#F0CF72",
  apricot: "#D98260",
  successBg: "#0F291E",
  successBorder: "#15803D",
  successFg: "#4ADE80",
  warningBg: "#2E230F",
  warningBorder: "#B45309",
  warningFg: "#FBBF24",
  dangerBg: "#2F1518",
  dangerBorder: "#DC2626",
  dangerFg: "#F87171",
  infoBg: "#13233A",
  infoBorder: "#2563EB",
  infoFg: "#93C5FD",
};

export function getThemeColors(scheme: "light" | "dark" | null | undefined): OwlThemeColors {
  return scheme === "dark" ? DARK_THEME : LIGHT_THEME;
}
