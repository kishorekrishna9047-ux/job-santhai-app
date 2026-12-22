package com.jobsanthai.controller;

import com.jobsanthai.dto.ApplyAllRequest;
import com.jobsanthai.dto.ApplyAllResponse;
import com.jobsanthai.service.ApplicationService;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.*;

@RestController
@RequestMapping("/api/applications")
public class ApplicationController {

    private final ApplicationService applicationService;

    public ApplicationController(ApplicationService applicationService) {
        this.applicationService = applicationService;
    }

    @PostMapping("/apply-all")
    public ResponseEntity<ApplyAllResponse> applyAll(
            Authentication authentication,
            @RequestBody(required = false) ApplyAllRequest request) {
        var jobIds = request != null ? request.getJobIds() : null;
        var lang = request != null ? request.getLanguage() : "en";
        return ResponseEntity.ok(applicationService.applyAll(authentication.getName(), jobIds, lang));
    }
}
