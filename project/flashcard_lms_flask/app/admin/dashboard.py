# Đảm nhiệm việc lấy số liệu từ MySQL và gửi sang giao diện Dashboard Admin.
from flask import render_template
from sqlalchemy import text

from app.extensions import db

from .blueprint import admin_bp
from .common import admin_required


@admin_bp.get("/dashboard")
@admin_required
def dashboard():

    # Thống kê tổng quan hệ thống
    stats_row = db.session.execute(
        text("""
            SELECT

                (SELECT COUNT(*)
                 FROM users) AS total_users,

                (SELECT COUNT(*)
                 FROM users u
                 JOIN roles r ON r.role_id = u.role_id
                 WHERE r.role_name = 'ADMIN')
                 AS admin_count,

                (SELECT COUNT(*)
                 FROM users u
                 JOIN roles r ON r.role_id = u.role_id
                 WHERE r.role_name = 'LECTURER')
                 AS lecturer_count,

                (SELECT COUNT(*)
                 FROM users u
                 JOIN roles r ON r.role_id = u.role_id
                 WHERE r.role_name = 'LEARNER')
                 AS learner_count,

                (SELECT COUNT(*)
                 FROM users
                 WHERE account_status = 'LOCKED')
                 AS locked_count,

                (SELECT COUNT(*)
                 FROM lecturer_requests
                 WHERE status = 'PENDING')
                 AS pending_lecturer_requests,

                (SELECT COUNT(*)
                 FROM vocabulary_reports
                 WHERE status = 'PENDING')
                 AS pending_vocabulary_reports,

                (SELECT COUNT(*)
                 FROM languages
                 WHERE status = 'ACTIVE')
                 AS active_languages,

                (SELECT COUNT(*)
                 FROM topics
                 WHERE status = 'ACTIVE')
                 AS active_topics,

                -- Tổng số bài học trong hệ thống
                (SELECT COUNT(*)
                 FROM lessons)
                 AS total_lessons,

                -- Tổng doanh thu từ các giao dịch AI thành công
                (SELECT COALESCE(SUM(p.amount), 0)
                 FROM payments p
                 WHERE p.status = 'SUCCESS'
                   AND p.paid_at IS NOT NULL
                   AND p.currency_code = 'VND')
                 AS total_revenue_vnd
        """)
    ).mappings().one()

    # Danh sách tài khoản mới
    recent_users = db.session.execute(
        text("""
            SELECT
                u.user_id,
                u.full_name,
                u.email,
                u.account_status,
                u.registered_at,
                r.role_name

            FROM users u

            JOIN roles r
                ON r.role_id = u.role_id

            ORDER BY
                u.registered_at DESC,
                u.user_id DESC

            LIMIT 6
        """)
    ).mappings().all()

    # Các yêu cầu trở thành Lecturer đang chờ
    pending_requests = db.session.execute(
        text("""
            SELECT
                lr.request_id,
                lr.specialization,
                lr.experience_years,
                lr.submitted_at,
                u.full_name,
                u.email

            FROM lecturer_requests lr

            JOIN users u
                ON u.user_id = lr.user_id

            WHERE lr.status = 'PENDING'

            ORDER BY
                lr.submitted_at ASC,
                lr.request_id ASC

            LIMIT 5
        """)
    ).mappings().all()

    return render_template(
        "admin/dashboard.html",

        stats=dict(stats_row),

        recent_users=[
            dict(row)
            for row in recent_users
        ],

        pending_requests=[
            dict(row)
            for row in pending_requests
        ],
    )