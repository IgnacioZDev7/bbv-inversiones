import { useState } from 'react';
import { useNavigate } from 'react-router';

type WizardStep = 1 | 2 | 3;

interface ProfileOnboardingWizardProps {
  onClose?: () => void;
}

function IdCardIcon({ className }: { className?: string }) {
  return (
    <svg className={className} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M3 7.5A1.5 1.5 0 014.5 6h15A1.5 1.5 0 0121 7.5v9a1.5 1.5 0 01-1.5 1.5h-15A1.5 1.5 0 013 16.5v-9zM7 15h2m-2-3h6m-6-3h.01M14.5 15h2.5" />
    </svg>
  );
}

function ShieldCheckIcon({ className }: { className?: string }) {
  return (
    <svg className={className} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75m-3-7.036A11.959 11.959 0 013.598 6 11.99 11.99 0 003 9.749c0 5.592 3.824 10.29 9 11.623 5.176-1.332 9-6.03 9-11.622 0-1.31-.21-2.571-.598-3.751h-.152c-3.196 0-6.1-1.248-8.25-3.285z" />
    </svg>
  );
}

function SparklesIcon({ className }: { className?: string }) {
  return (
    <svg className={className} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.5}>
      <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09zM18.259 8.715L18 9.75l-.259-1.035a3.375 3.375 0 00-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 002.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 002.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 00-2.456 2.456z" />
    </svg>
  );
}

const STEP_CONFIG = [
  {
    step: 1 as WizardStep,
    title: 'Bienvenido al Simulador IA',
    icon: SparklesIcon,
    body: 'Antes de proyectar inversiones necesitamos algunos datos personales mínimos para personalizar tus resultados y cumplir con los procesos de verificación del sistema.',
  },
  {
    step: 2 as WizardStep,
    title: 'Datos obligatorios',
    icon: IdCardIcon,
    body: 'Necesitas completar: Cédula de Identidad, Celular y Apellido Paterno. Sin estos datos no es posible verificar tu identidad para usar el simulador.',
  },
  {
    step: 3 as WizardStep,
    title: 'Después, verificación biométrica',
    icon: ShieldCheckIcon,
    body: 'Una vez completado tu perfil, te pediremos una verificación biométrica rápida (documento + rostro) antes de mostrarte el simulador.',
  },
];

export default function ProfileOnboardingWizard({ onClose }: ProfileOnboardingWizardProps) {
  const navigate = useNavigate();
  const [step, setStep] = useState<WizardStep>(1);

  const current = STEP_CONFIG[step - 1];
  const Icon = current.icon;

  const handleNext = () => {
    if (step < 3) {
      setStep((s) => (s + 1) as WizardStep);
    } else {
      navigate('/complete-profile');
    }
  };

  return (
    <div className="fixed inset-0 z-[100000] flex items-center justify-center bg-gray-950/60 backdrop-blur-sm p-4">
      <div className="relative w-full max-w-lg overflow-hidden rounded-3xl border border-gray-200/50 bg-white shadow-2xl animate-fade-in dark:border-gray-700/50 dark:bg-gray-900">
        <div className="relative overflow-hidden px-6 pt-6 pb-4">
          <div className="absolute -right-20 -top-20 h-40 w-40 rounded-full bg-brand-500/5 blur-3xl" />
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-lg font-black text-gray-900 dark:text-white">Completa tu Perfil</h2>
              <p className="text-[11px] font-medium text-gray-400 mt-0.5">
                Paso {step} de 3
              </p>
            </div>
            {onClose && (
              <button
                onClick={onClose}
                className="flex h-8 w-8 items-center justify-center rounded-xl bg-gray-100 text-gray-400 hover:bg-gray-200 dark:bg-gray-800 dark:hover:bg-gray-700 transition-all"
              >
                <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            )}
          </div>

          <div className="flex items-center justify-center gap-3">
            {([1, 2, 3] as WizardStep[]).map((s) => {
              const isActive = step === s;
              const isDone = step > s;
              return (
                <div key={s} className="flex items-center gap-3">
                  <div
                    className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-xs font-black transition-all duration-500 ${
                      isActive
                        ? 'bg-brand-500 text-white scale-110 shadow-lg shadow-brand-500/30'
                        : isDone
                          ? 'bg-emerald-500 text-white'
                          : 'bg-gray-100 text-gray-400 dark:bg-gray-800'
                    }`}
                  >
                    {s}
                  </div>
                  {s < 3 && (
                    <div className={`h-px w-8 transition-all duration-500 ${isDone ? 'bg-emerald-400' : 'bg-gray-200 dark:bg-gray-700'}`} />
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="px-6 pb-6">
          <div className="rounded-2xl bg-gray-50 dark:bg-gray-800/50 p-8 text-center">
            <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-brand-100 dark:bg-brand-500/10">
              <Icon className="h-8 w-8 text-brand-500" />
            </div>
            <h3 className="text-sm font-black text-gray-900 dark:text-white uppercase tracking-wide mb-2">
              {current.title}
            </h3>
            <p className="text-xs leading-relaxed text-gray-500 dark:text-gray-400">
              {current.body}
            </p>
          </div>

          <button
            onClick={handleNext}
            className="mt-6 w-full rounded-2xl bg-brand-500 px-6 py-3.5 text-xs font-black uppercase tracking-[0.2em] text-white hover:bg-brand-600 active:scale-95 transition-all shadow-xl shadow-brand-500/20"
          >
            {step < 3 ? 'Siguiente' : 'Ir a Completar mi Perfil'}
          </button>
        </div>
      </div>
    </div>
  );
}
