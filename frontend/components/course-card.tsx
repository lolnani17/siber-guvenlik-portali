import Link from "next/link";
import type { Course } from "@/lib/courses";
import { Icon } from "@/components/icons";

export function CourseCard({ course, href }: { course: Course; href: string }) {
  return (
    <Link
      href={href}
      className="flex items-center rounded-xl border border-border bg-surface px-7 py-5 hover:border-border-strong"
    >
      <span>
        <span className="block text-[13px] font-semibold text-muted">
          {course.code}, {course.term}
        </span>
        <span className="mt-1 block font-serif text-[28px] font-medium">{course.title}</span>
      </span>
      <span className="ml-auto flex items-center gap-1 text-[15px] font-semibold text-accent">
        Derse git <Icon name="chevronRight" size={20} />
      </span>
    </Link>
  );
}
