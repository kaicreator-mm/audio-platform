import { createBrowserRouter } from "react-router-dom";
import { App } from "./App";
import { featureRoutes } from "./featureRoutes";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <App />,
    children: featureRoutes,
  },
]);