import { Navigate, useParams } from "react-router-dom";

/**
 * 一站式对接入口。
 *
 * 该入口只承担 task_id 的转发，不渲染原文、抽取结果或其他业务内容；
 * 真正的审核界面在 /integration/review/:taskId。
 */
export default function IntegrationTaskPage() {
  const { taskId = "" } = useParams();

  if (!taskId) {
    return <Navigate to="/integration/review" replace />;
  }
  return <Navigate to={`/integration/review/${taskId}`} replace />;
}
