import { BrowserRouter as Router, Routes, Route, Navigate } from "react-router";
import LandingPage from "./pages/Landing/LandingPage";
import SignIn from "./pages/AuthPages/SignIn";
import Unauthorized from "./pages/AuthPages/Unauthorized";
import NotFound from "./pages/OtherPage/NotFound";
import AppLayout from "./layout/AppLayout";
import { ScrollToTop } from "./components/common/ScrollToTop";
import TituloPestana from "./components/common/TituloPestana";
import { AuthProvider } from "./context/AuthContext";
import { UIFeedbackProvider } from "./context/UIFeedbackContext";
import ProtectedRoute from "./routes/ProtectedRoute";
import RedireccionProyeccion from "./routes/RedireccionProyeccion";
import Home from "./pages/Dashboard/Home";
import CompleteProfile from "./pages/Profile/CompleteProfile";
import { CompanyDetail } from "./pages/CompanyDetail";
import ChatPage from "./pages/Chat/ChatPage";

// Admin
import { AdminDashboard, UsersManagement, CompaniesManagement, SectorsManagement, ProcessAudit, BackupsManagement } from "./pages/Admin";
import AdminCompanyDetail from "./pages/Admin/CompanyDetail";
// Analyst
import { AnalystDashboard, AnalystCompanies, FinancialReports, ManualPipeline } from "./pages/Analyst";
import Indicators from "./pages/Analyst/Indicators";
// Auditor
import { AuditorDashboard, ProcessHistory, GeneratedReports, BitacoraAuditoria } from "./pages/Auditor";
// Investor
import { InvestorDashboard, InvestorCompanies, InvestorIndicators, Recommendations } from "./pages/Investor";
// Proyección financiera (reemplaza al simulador SVM, retirado)
import { ProyeccionFinanciera } from "./pages/Proyeccion";
// Revisión humana de reportes
import ColaRevision from "./pages/Revision/ColaRevision";
import RevisionReporte from "./pages/Revision/RevisionReporte";

const TODOS_LOS_ROLES = ['Administrador', 'Analista', 'Auditor', 'Inversionista'] as const;

export default function App() {
  return (
    <UIFeedbackProvider>
    <AuthProvider>
      <Router>
        <ScrollToTop />
        <TituloPestana />
        <Routes>
          {/* Raíz: sin sesión va a la landing; con sesión, al panel del rol (Home). */}
          <Route path="/" element={<Home />} />
          {/* Landing pública: fuera de ProtectedRoute y de AppLayout. */}
          <Route path="/inicio" element={<LandingPage />} />
          <Route path="/signin" element={<SignIn />} />
          <Route path="/unauthorized" element={<Unauthorized />} />

          <Route element={<AppLayout />}>
            <Route element={<ProtectedRoute allowedRoles={[...TODOS_LOS_ROLES]} />}>
              <Route path="/perfil" element={<CompleteProfile />} />
              {/* Rutas anteriores del perfil (menú de la plantilla y onboarding). */}
              <Route path="/complete-profile" element={<Navigate to="/perfil" replace />} />
              <Route path="/profile" element={<Navigate to="/perfil" replace />} />
              <Route path="/company/:id" element={<CompanyDetail />} />
              <Route path="/chat" element={<ChatPage />} />
              {/* La proyección se realiza desde la ficha de la empresa; la ruta vieja redirige. */}
              <Route path="/proyeccion" element={<RedireccionProyeccion />} />
              {/* URL del simulador retirado: los enlaces guardados llevan a la Proyección financiera */}
              <Route path="/investor/simulations" element={<Navigate to="/proyeccion" replace />} />
            </Route>

            {/* Admin */}
            <Route element={<ProtectedRoute allowedRoles={['Administrador']} />}>
              <Route path="/admin" element={<AdminDashboard />} />
              <Route path="/admin/users" element={<UsersManagement />} />
              <Route path="/admin/companies" element={<CompaniesManagement />} />
              <Route path="/admin/companies/:id" element={<AdminCompanyDetail />} />
              <Route path="/admin/sectors" element={<SectorsManagement />} />
              <Route path="/admin/audit" element={<ProcessAudit />} />
              <Route path="/admin/backups" element={<BackupsManagement />} />
              <Route path="/admin/proyeccion" element={<ProyeccionFinanciera />} />
            </Route>

            {/* Analyst */}
            <Route element={<ProtectedRoute allowedRoles={['Analista']} />}>
              <Route path="/analyst" element={<AnalystDashboard />} />
              <Route path="/analyst/companies" element={<AnalystCompanies />} />
              <Route path="/analyst/indicators" element={<Indicators />} />
            </Route>

            {/* Reportes y pipeline: compartidas por Administrador y Analista
                (CanManageData en el backend). Rutas neutras, sin prefijo de rol. */}
            <Route element={<ProtectedRoute allowedRoles={['Administrador', 'Analista']} />}>
              <Route path="/reportes" element={<FinancialReports />} />
              <Route path="/pipeline" element={<ManualPipeline />} />
              <Route path="/analyst/reports" element={<Navigate to="/reportes" replace />} />
              <Route path="/analyst/pipeline" element={<Navigate to="/pipeline" replace />} />
            </Route>

            {/* Auditor */}
            <Route element={<ProtectedRoute allowedRoles={['Auditor']} />}>
              <Route path="/auditor" element={<AuditorDashboard />} />
              <Route path="/auditor/history" element={<ProcessHistory />} />
              <Route path="/auditor/reports" element={<GeneratedReports />} />
            </Route>

            {/* Bitácora de auditoría: Administrador y Auditor (GET /api/auditoria/) */}
            <Route element={<ProtectedRoute allowedRoles={['Administrador', 'Auditor']} />}>
              <Route path="/auditor/logs" element={<BitacoraAuditoria />} />
            </Route>

            {/* Revisión humana: Administrador y Analista deciden; el Auditor solo consulta. */}
            <Route element={<ProtectedRoute allowedRoles={['Administrador', 'Analista', 'Auditor']} />}>
              <Route path="/reportes/revision" element={<ColaRevision />} />
              <Route path="/reportes/:id/revision" element={<RevisionReporte />} />
            </Route>

            {/* Investor */}
            <Route element={<ProtectedRoute allowedRoles={['Inversionista']} />}>
              <Route path="/investor" element={<InvestorDashboard />} />
              <Route path="/investor/companies" element={<InvestorCompanies />} />
              <Route path="/investor/indicators" element={<InvestorIndicators />} />
              <Route path="/investor/recommendations" element={<Recommendations />} />
            </Route>
          </Route>

          <Route path="*" element={<NotFound />} />
        </Routes>
      </Router>
    </AuthProvider>
    </UIFeedbackProvider>
  );
}
