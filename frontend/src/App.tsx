import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppLayout } from "@/components/layout/AppLayout";
import { ProtectedRoute } from "@/components/ProtectedRoute";
import { Dashboard } from "@/pages/Dashboard";
import { Login } from "@/pages/Login";
import { Register } from "@/pages/Register";
import { PlaceholderPage } from "@/pages/PlaceholderPage";
import { JobsPage } from "@/pages/jobs/JobsPage";
import { NewJobPage } from "@/pages/jobs/NewJobPage";
import { JobDetailPage } from "@/pages/jobs/JobDetailPage";
import { ExecutionsPage } from "@/pages/ExecutionsPage";
import { WorkersPage } from "@/pages/WorkersPage";
import { SchedulesPage } from "@/pages/SchedulesPage";
import { QueuesPage } from "@/pages/QueuesPage";

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route element={<ProtectedRoute />}>
          <Route element={<AppLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="jobs" element={<JobsPage />} />
            <Route path="jobs/new" element={<NewJobPage />} />
            <Route path="jobs/:id" element={<JobDetailPage />} />
            <Route path="schedules" element={<SchedulesPage />} />
            <Route path="executions" element={<ExecutionsPage />} />
            <Route path="workers" element={<WorkersPage />} />
            <Route path="queues" element={<QueuesPage />} />
            <Route path="analytics" element={<PlaceholderPage path="/analytics" />} />
            <Route path="logs" element={<PlaceholderPage path="/logs" />} />
            <Route path="health" element={<PlaceholderPage path="/health" />} />
            <Route path="settings" element={<PlaceholderPage path="/settings" />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Route>
      </Routes>
    </BrowserRouter>
  );
}
