import { createBrowserRouter } from "react-router-dom";

import App from "./App";
import DocumentsPage from "./pages/DocumentsPage";
import ExtractionPage from "./pages/ExtractionPage";
import IntegrationReviewPage from "./pages/IntegrationReviewPage";
import IntegrationTaskPage from "./pages/IntegrationTaskPage";
import IssuesPage from "./pages/IssuesPage";
import RequirementsPage from "./pages/RequirementsPage";
import VocabularyPage from "./pages/VocabularyPage";

export const router = createBrowserRouter([
  {
    // 一站式解析：独立页面，不进入带侧边栏的工作区壳。
    path: "/integration/task/:taskId",
    element: <IntegrationTaskPage />
  },
  {
    // 对接入口不展示内容，只把 task_id 转到独立审核页。
    path: "/integration/review",
    element: <IntegrationReviewPage />
  },
  {
    path: "/integration/review/:taskId",
    element: <IntegrationReviewPage />
  },
  {
    path: "/",
    element: <App />,
    children: [
      { index: true, element: <DocumentsPage /> },
      { path: "documents/:documentId", element: <ExtractionPage /> },
      { path: "issues", element: <IssuesPage /> },
      { path: "dictionary", element: <VocabularyPage /> },
      { path: "requirements", element: <RequirementsPage /> }
    ]
  }
]);
