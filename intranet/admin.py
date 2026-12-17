from django.contrib import admin
from .models import Task, IntranetAccess, BoardColumn, ItemValue, MuralPost


@admin.register(MuralPost)
class MuralPostAdmin(admin.ModelAdmin):
    list_display = ("body", "author", "created_at")
    search_fields = ("body", "author__username", "author__first_name")
    list_filter = ("created_at",)


@admin.register(BoardColumn)
class BoardColumnAdmin(admin.ModelAdmin):
    list_display = ("label", "board", "kind", "is_system", "order", "active")
    list_filter = ("kind", "is_system", "active")
    search_fields = ("label", "key")


@admin.register(ItemValue)
class ItemValueAdmin(admin.ModelAdmin):
    list_display = ("item", "column", "value")
    search_fields = ("item__name",)


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "priority", "due_date", "created_at")
    list_filter = ("status", "priority")
    search_fields = ("title", "description")
    filter_horizontal = ("assignees",)


@admin.register(IntranetAccess)
class IntranetAccessAdmin(admin.ModelAdmin):
    list_display = ("user", "is_manager", "menu_eventos", "menu_tarefas",
                    "menu_calendario", "menu_repositorio", "menu_equipe")
    list_filter = ("is_manager",)
    search_fields = ("user__username", "user__first_name", "user__last_name")
    autocomplete_fields = ("user",)
