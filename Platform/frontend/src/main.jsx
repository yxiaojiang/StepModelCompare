import React from "react";
import { createRoot } from "react-dom/client";

import { Workbench } from "./Workbench.jsx";
import "./glass.css";
import "./shell.css";
import "./workbench.css";
import "./platform.css";
import "./ledger.css";

createRoot(document.getElementById("root")).render(<Workbench />);
