import { Link } from "react-router-dom";

export function LinkedInLogo({ to = "/" }: { to?: string }) {
  return (
    <Link className="inline-flex items-center gap-2 text-linkedin-blue" to={to}>
      <span className="text-[31px] font-bold tracking-normal">Linked</span>
      <span className="grid h-8 w-8 place-items-center rounded bg-linkedin-blue text-xl font-black leading-none text-white">
        in
      </span>
    </Link>
  );
}
