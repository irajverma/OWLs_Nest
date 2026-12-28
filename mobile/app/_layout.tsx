import { useEffect, useRef } from "react";
import { Stack, useRouter, useSegments } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider } from "react-native-safe-area-context";

import { AppStateProvider, useAppState } from "../src/context/AppStateContext";

void SplashScreen.preventAutoHideAsync();

function RootNavigator() {
  const { hydrated, preferences, resolvedThemeMode, colors } = useAppState();
  const router = useRouter();
  const segments = useSegments();
  const promptedOnboardingRef = useRef(false);

  useEffect(() => {
    if (!hydrated) {
      return;
    }
    void SplashScreen.hideAsync();

    if (!preferences.onboardingCompleted && !promptedOnboardingRef.current) {
      const currentFirstSegment = segments[0];
      if (currentFirstSegment !== "onboarding") {
        promptedOnboardingRef.current = true;
        router.push("/onboarding");
      }
    }
  }, [hydrated, preferences.onboardingCompleted, router, segments]);

  return (
    <>
      <StatusBar style={resolvedThemeMode === "dark" ? "light" : "dark"} />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: colors.surface },
          headerTintColor: colors.foreground,
          headerTitleStyle: { fontWeight: "700" },
          contentStyle: { backgroundColor: colors.background },
        }}
      >
        <Stack.Screen name="(tabs)" options={{ headerShown: false }} />
        <Stack.Screen
          name="onboarding"
          options={{
            title: "Personalize Your Scan",
            presentation: "modal",
            headerBackTitle: "Close",
          }}
        />
        <Stack.Screen
          name="product/[barcode]"
          options={{
            title: "Nutrition Report",
            headerBackTitle: "Back",
          }}
        />
      </Stack>
    </>
  );
}

export default function RootLayout() {
  return (
    <SafeAreaProvider>
      <AppStateProvider>
        <RootNavigator />
      </AppStateProvider>
    </SafeAreaProvider>
  );
}
